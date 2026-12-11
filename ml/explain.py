"""
Explainability: SHAP drivers + plain-English LLM summary.        Owner: Member 3

The LLM (Groq or Gemini free tier) only rewrites the SHAP output into a
short sentence for the analyst. It never decides the risk level. Without an
API key in .env, or if the call fails, a template sentence is used instead.
"""

from functools import lru_cache
import logging
import os

from dotenv import load_dotenv
import httpx
import pandas as pd
import shap

from ml.models import _build_model_row, _load_artifacts

load_dotenv()

logger = logging.getLogger(__name__)


def _to_python_scalar(value):
    """Convert numpy/pandas scalars to plain Python types for JSON serialization."""
    if value is None:
        return None
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float, str)):
        return value
    return float(value)


@lru_cache(maxsize=1)
def _get_explainer(xgb_model):
    """Build and cache the SHAP TreeExplainer for the loaded XGBoost model."""
    return shap.TreeExplainer(xgb_model)


def _stub_shap_drivers(feature_dict: dict, top_n: int) -> list:
    """Fallback driver heuristic used only when trained model artifacts are missing."""
    fake_impacts = {
        "amount_to_avg_ratio": (feature_dict.get("amount_to_avg_ratio", 1.0) - 1.0) * 0.2,
        "is_night": feature_dict.get("is_night", 0) * 0.15,
        "txn_count_last_1h": (feature_dict.get("txn_count_last_1h", 1) - 1) * 0.05,
        "hour": 0.01,
    }
    ranked = sorted(fake_impacts.items(), key=lambda item: abs(item[1]), reverse=True)
    return [
        {
            "feature": name,
            "value": _to_python_scalar(feature_dict.get(name)),
            "impact": round(float(impact), 3),
        }
        for name, impact in ranked[:top_n]
    ]


def get_shap_drivers(feature_dict: dict, top_n: int = 3) -> list:
    """
    Return the top features pushing the fraud score up or down.

    Uses real SHAP values from the trained XGBoost model when available,
    falling back to the stub if model files are missing.
    """
    artifacts = _load_artifacts()
    xgb_model = artifacts.get("xgb_model")
    feature_cols = artifacts.get("feature_cols")
    if xgb_model is None or not feature_cols:
        return _stub_shap_drivers(feature_dict, top_n)

    row = _build_model_row(feature_dict, feature_cols)
    explainer = _get_explainer(xgb_model)
    shap_values = explainer.shap_values(row)[0]

    drivers = _group_drivers(feature_cols, shap_values, row, feature_dict)
    ranked = sorted(drivers, key=lambda d: abs(d["impact"]), reverse=True)
    for driver in ranked:
        driver["impact"] = round(driver["impact"], 3)
    return ranked[:top_n]


def get_shap_drivers_batch(feature_dicts: list, top_n: int = 5) -> list:
    """get_shap_drivers() for many transactions at once (one SHAP call)."""
    artifacts = _load_artifacts()
    model, cols = artifacts.get("xgb_model"), artifacts.get("feature_cols")
    if not feature_dicts:
        return []
    if model is None or not cols:
        return [_stub_shap_drivers(f, top_n) for f in feature_dicts]

    rows = [_build_model_row(f, cols) for f in feature_dicts]
    values = _get_explainer(model).shap_values(pd.concat(rows, ignore_index=True))
    result = []
    for features, row, shap_row in zip(feature_dicts, rows, values):
        drivers = _group_drivers(cols, shap_row, row, features)
        drivers.sort(key=lambda d: abs(d["impact"]), reverse=True)
        result.append([{**d, "impact": round(d["impact"], 3)} for d in drivers[:top_n]])
    return result


# Model columns that describe the same thing for an analyst. Their SHAP values
# are added together (SHAP values are additive), so the chart shows one
# "Merchant category" bar instead of e.g. "category_shopping_net = 0".
AMOUNT_COLUMNS = {"amt", "log_amt"}
CATEGORY_PREFIX = "category_"


def _group_drivers(feature_cols, shap_values, row, feature_dict) -> list:
    """Turn per-column SHAP values into analyst-readable drivers."""
    impacts = {}
    values = {}
    for name, impact in zip(feature_cols, shap_values):
        if name in AMOUNT_COLUMNS:
            key = "amount"
            values[key] = _to_python_scalar(row["amt"].iloc[0]) if "amt" in row else None
        elif name.startswith(CATEGORY_PREFIX):
            key = "merchant_category"
            values[key] = feature_dict.get("merchant_category") or feature_dict.get("category")
        else:
            key = name
            values[key] = _to_python_scalar(row[name].iloc[0])
        impacts[key] = impacts.get(key, 0.0) + float(impact)

    return [
        {"feature": key, "value": values[key], "impact": impact}
        for key, impact in impacts.items()
    ]


# --- LLM summary -------------------------------------------------------------

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
# Free-tier models; override in .env if a model is retired.
DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
LLM_TIMEOUT_SECONDS = 5
MAX_SUMMARY_CHARS = 600

# Analyst-readable names for the drivers (see _group_drivers()).
DRIVER_LABELS = {
    "amount": "amount",
    "merchant_category": "merchant category",
    "amount_to_avg_ratio_30d": "amount compared with the account's 30-day average",
    "txn_count_1h": "number of transactions from this account in the last hour",
    "time_delta_seconds": "time since the account's previous transaction",
    "is_night": "made at night (1 = yes)",
    "hour": "hour of the day",
    "day_of_week": "day of the week (0 = Monday)",
    "distance_km": "distance between customer and merchant",
    "age": "customer age",
    "city_pop": "population of the customer's city",
    "gender": "customer gender",
}

SYSTEM_PROMPT = (
    "You explain fraud-detection results to a bank analyst. Write exactly two "
    "short sentences in plain English. Use only the facts given: do not invent "
    "names, amounts, reasons or history, and do not mention SHAP or internal "
    "field names. Do not decide whether it is fraud. "
    "Sentence 1: which FACTORS raised and which lowered the fraud score. "
    "Sentence 2: the HIGH SCORES with their numbers as digits, or, if there "
    "are none, say that none of the risk checks scored high. "
    "Scores are not factors: never say a score raised or lowered anything."
)

# A component score at or above this is "high" in the summary.
HIGH_SCORE = 50
SCORE_NAMES = {
    "M": "fraud model",
    "B": "anomaly (unusual compared with normal transactions)",
    "S": "velocity (burst of transactions from this account)",
    "G": "network (receiver paid by many accounts or flagged before)",
}


def _template_summary(drivers: list, scores: dict) -> str:
    """The summary used when no LLM is configured or the call fails."""
    top = ", ".join(d["feature"] for d in drivers) or "no strong signals"
    return (
        f"This transaction was scored mainly because of: {top}. "
        f"Model score M={scores.get('M')}, anomaly score B={scores.get('B')}."
    )


def _readable(feature: str, value) -> str:
    """Driver values as an analyst would write them (the LLM repeats them as given)."""
    if not isinstance(value, (int, float)):
        return str(value).replace("_", " ")
    if feature == "amount":
        return f"${value:,.2f}"
    if feature.startswith("amount_to_avg_ratio"):
        return f"{value:.1f} times the average"
    if feature == "time_delta_seconds":
        return f"{value / 3600:.1f} hours" if value >= 3600 else f"{value / 60:.0f} minutes"
    if feature == "distance_km":
        return f"{value:.0f} km"
    return f"{value:g}"


def _build_prompt(drivers: list, scores: dict) -> str:
    """
    The facts the LLM may use: the top drivers, and which scores are high.
    Which scores count as high is decided here, not by the LLM.
    """
    lines = ["FACTORS:"]
    for d in drivers:
        label = DRIVER_LABELS.get(d["feature"], d["feature"].replace("_", " "))
        direction = "raised" if d["impact"] > 0 else "lowered"
        lines.append(f"- {label} = {_readable(d['feature'], d['value'])}: {direction} the fraud score")
    if not drivers:
        lines.append("- none stood out")

    lines += ["", f"HIGH SCORES (0-100, {HIGH_SCORE} or more):"]
    high = [
        f"- {name} = {scores[key]:.0f}"
        for key, name in SCORE_NAMES.items()
        if isinstance(scores.get(key), (int, float)) and scores[key] >= HIGH_SCORE
    ]
    lines += high or ["- none"]
    return "\n".join(lines)


def _ask_groq(api_key: str, prompt: str) -> str:
    model = os.getenv("GROQ_MODEL") or DEFAULT_GROQ_MODEL
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
        "max_tokens": 300,
    }
    if "gpt-oss" in model:
        # A reasoning model: by default it spends the whole token budget
        # thinking and returns empty text. "low" answers in about a second.
        body["reasoning_effort"] = "low"
    response = httpx.post(
        GROQ_URL,
        headers={"Authorization": f"Bearer {api_key}"},
        json=body,
        timeout=LLM_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"]


def _ask_gemini(api_key: str, prompt: str) -> str:
    model = os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
    response = httpx.post(
        GEMINI_URL.format(model=model),
        headers={"x-goog-api-key": api_key},
        json={
            "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 300},
        },
        timeout=LLM_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    return response.json()["candidates"][0]["content"]["parts"][0]["text"]


def generate_llm_summary(drivers: list, scores: dict) -> str:
    """
    Ask a free-tier LLM to explain the drivers in two sentences.

    Tries Groq if GROQ_API_KEY is set, then Gemini if GEMINI_API_KEY is set.
    With no key, or if every call fails (timeout, HTTP error, bad response),
    it returns the template sentence, so /predict-fraud never fails because
    of the LLM.
    """
    providers = [
        ("Groq", os.getenv("GROQ_API_KEY"), _ask_groq),
        ("Gemini", os.getenv("GEMINI_API_KEY"), _ask_gemini),
    ]
    prompt = None
    for name, api_key, ask in providers:
        if not api_key:
            continue
        prompt = prompt or _build_prompt(drivers, scores)
        try:
            text = " ".join(str(ask(api_key, prompt)).split())
        except Exception as exc:  # any failure falls back; never break scoring
            logger.warning("%s summary failed, using template: %s", name, type(exc).__name__)
            continue
        if text:
            return text[:MAX_SUMMARY_CHARS]
        logger.warning("%s returned an empty summary, using template", name)
    return _template_summary(drivers, scores)


def explain(feature_dict: dict, scores: dict) -> dict:
    """
    Build the explanation shown to the analyst.

    Returns:
        {"top_drivers": list[{"feature", "value", "impact"}], "summary": str}
    """
    drivers = get_shap_drivers(feature_dict)
    summary = generate_llm_summary(drivers, scores)
    return {"top_drivers": drivers, "summary": summary}

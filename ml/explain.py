"""
Explainability: SHAP drivers + plain-English LLM summary.        Owner: Member 3

The LLM (Groq or Gemini free tier) only rewrites the SHAP output into a
short sentence for the analyst. It never decides the risk level.
"""

from functools import lru_cache
import os

from dotenv import load_dotenv
import shap

from ml.models import _build_model_row, _load_artifacts

load_dotenv()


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

    ranked = sorted(
        zip(feature_cols, shap_values),
        key=lambda item: abs(float(item[1])),
        reverse=True,
    )
    return [
        {
            "feature": name,
            "value": _to_python_scalar(row[name].iloc[0]),
            "impact": round(float(impact), 3),
        }
        for name, impact in ranked[:top_n]
    ]


def generate_llm_summary(drivers: list, scores: dict) -> str:
    """
    Ask a free-tier LLM to explain the drivers in one or two sentences.

    STUB: returns a template sentence. No network call is made yet.
    """
    # TODO (Member 3): STUB - if GROQ_API_KEY (or GEMINI_API_KEY) is set, send
    # the drivers and scores to the API with httpx and return its text.
    # Always keep this template as the fallback if the API call fails.
    _api_key = os.getenv("GROQ_API_KEY") or os.getenv("GEMINI_API_KEY")

    top = ", ".join(d["feature"] for d in drivers) or "no strong signals"
    return (
        f"This transaction was scored mainly because of: {top}. "
        f"Model score M={scores.get('M')}, anomaly score B={scores.get('B')}."
    )


def explain(feature_dict: dict, scores: dict) -> dict:
    """
    Build the explanation shown to the analyst.

    Returns:
        {"top_drivers": list[{"feature", "value", "impact"}], "summary": str}
    """
    drivers = get_shap_drivers(feature_dict)
    summary = generate_llm_summary(drivers, scores)
    return {"top_drivers": drivers, "summary": summary}

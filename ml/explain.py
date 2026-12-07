"""
Explainability: SHAP drivers + plain-English LLM summary.        Owner: Member 3

The LLM (Groq or Gemini free tier) only rewrites the SHAP output into a
short sentence for the analyst. It never decides the risk level.
"""

import os

from dotenv import load_dotenv
import httpx

load_dotenv()

_GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
_GROQ_MODEL = "llama-3.1-8b-instant"
_GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    "gemini-2.0-flash:generateContent"
)
_LLM_TIMEOUT_SECONDS = 5.0


def get_shap_drivers(feature_dict: dict, top_n: int = 3) -> list:
    """
    Return the top features pushing the fraud score up or down.

    STUB: fakes SHAP values from a few simple features.
    """
    # TODO (Member 3): STUB - use shap.TreeExplainer(xgb_model) on the real features.
    fake_impacts = {
        "amount_to_avg_ratio": (feature_dict.get("amount_to_avg_ratio", 1.0) - 1.0) * 0.2,
        "is_night": feature_dict.get("is_night", 0) * 0.15,
        "txn_count_last_1h": (feature_dict.get("txn_count_last_1h", 1) - 1) * 0.05,
        "hour": 0.01,
    }
    ranked = sorted(fake_impacts.items(), key=lambda item: abs(item[1]), reverse=True)
    return [
        {"feature": name, "value": feature_dict.get(name), "impact": round(impact, 3)}
        for name, impact in ranked[:top_n]
    ]


def _fallback_summary(drivers: list, scores: dict) -> str:
    """Deterministic summary used when no LLM key is set or the API call fails."""
    top = ", ".join(d["feature"] for d in drivers) or "no strong signals"
    return (
        f"This transaction was scored mainly because of: {top}. "
        f"Model score M={scores.get('M')}, anomaly score B={scores.get('B')}."
    )


def _build_llm_prompt(drivers: list, scores: dict) -> str:
    """Format risk scores and SHAP drivers into a grounded prompt for the LLM."""
    driver_lines = ", ".join(
        f"{d['feature']}={d.get('value')} (impact {float(d['impact']):+.3f})"
        for d in drivers
    ) or "none"
    return (
        "Explain this fraud risk assessment in 2 concise sentences for a bank analyst. "
        "Use only the provided scores and drivers; do not invent any facts or numbers.\n"
        f"Component scores (0-100): M={scores.get('M')}, B={scores.get('B')}, "
        f"S={scores.get('S')}, G={scores.get('G')}.\n"
        f"Top SHAP drivers (positive pushes toward fraud, negative toward genuine): "
        f"{driver_lines}."
    )


def _call_groq(api_key: str, prompt: str) -> str | None:
    response = httpx.post(
        _GROQ_URL,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": _GROQ_MODEL,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a concise financial fraud analyst assistant. "
                        "Reply in exactly 2 plain-English sentences based only on "
                        "the provided data."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
        },
        timeout=_LLM_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    text = response.json()["choices"][0]["message"]["content"]
    return text.strip() if isinstance(text, str) and text.strip() else None


def _call_gemini(api_key: str, prompt: str) -> str | None:
    response = httpx.post(
        _GEMINI_URL,
        headers={
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
        },
        json={"contents": [{"parts": [{"text": prompt}]}]},
        timeout=_LLM_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    text = response.json()["candidates"][0]["content"]["parts"][0]["text"]
    return text.strip() if isinstance(text, str) and text.strip() else None


def generate_llm_summary(drivers: list, scores: dict) -> str:
    """
    Ask a free-tier LLM to explain the drivers in one or two sentences.

    Uses GROQ_API_KEY (or GEMINI_API_KEY) if set; falls back to the template
    sentence without raising if no key is configured or the request fails.
    """
    groq_key = (os.getenv("GROQ_API_KEY") or "").strip()
    gemini_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not groq_key and not gemini_key:
        return _fallback_summary(drivers, scores)

    prompt = _build_llm_prompt(drivers, scores)

    if groq_key:
        try:
            text = _call_groq(groq_key, prompt)
            if text:
                return text
        except Exception:
            pass

    if gemini_key:
        try:
            text = _call_gemini(gemini_key, prompt)
            if text:
                return text
        except Exception:
            pass

    return _fallback_summary(drivers, scores)


def explain(feature_dict: dict, scores: dict) -> dict:
    """
    Build the explanation shown to the analyst.

    Returns:
        {"top_drivers": list[{"feature", "value", "impact"}], "summary": str}
    """
    drivers = get_shap_drivers(feature_dict)
    summary = generate_llm_summary(drivers, scores)
    return {"top_drivers": drivers, "summary": summary}

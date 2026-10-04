"""
Dynamic Risk Score calculation.                                 Owner: Member 3

    R = 0.40*M + 0.25*B + 0.20*S + 0.15*G      (every input is 0-100)

Risk bands use half-open intervals (lower bound excluded, upper included):
    Low       0  <= R <= 30   -> auto-approve
    Medium    30 <  R <= 60   -> OTP verification
    High      60 <  R <= 85   -> analyst review
    Critical  85 <  R <= 100  -> freeze account
"""

# Weight of each component score. They add up to 1.0.
WEIGHTS = {
    "M": 0.40,  # XGBoost model score
    "B": 0.25,  # Isolation Forest anomaly score
    "S": 0.20,  # Sequence / velocity score
    "G": 0.15,  # Graph (NetworkX) score
}

# (upper bound, level, action) checked in order.
RISK_BANDS = [
    (30, "Low", "auto_approve"),
    (60, "Medium", "otp_verification"),
    (85, "High", "analyst_review"),
    (100, "Critical", "freeze_account"),
]


def _clamp(value: float) -> float:
    """Keep a score inside the 0-100 range."""
    return max(0.0, min(100.0, float(value)))


def get_risk_band(risk_score: float) -> tuple:
    """Return (level, action) for a risk score between 0 and 100."""
    for upper, level, action in RISK_BANDS:
        if risk_score <= upper:
            return level, action
    # Only reachable if the score is above 100, which _clamp prevents.
    return "Critical", "freeze_account"


def compute_risk_score(scores: dict) -> dict:
    """
    Combine the four component scores into one Dynamic Risk Score.

    Args:
        scores: {"M": float, "B": float, "S": float, "G": float}, each 0-100.

    Returns:
        {"R": float, "level": str, "action": str}
    """
    missing = [key for key in WEIGHTS if key not in scores]
    if missing:
        raise ValueError(f"Missing component scores: {missing}")

    risk_score = sum(weight * _clamp(scores[key]) for key, weight in WEIGHTS.items())
    risk_score = round(risk_score, 2)

    level, action = get_risk_band(risk_score)
    return {"R": risk_score, "level": level, "action": action}

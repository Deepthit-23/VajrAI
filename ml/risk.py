"""
Dynamic Risk Score calculation.

    R = 0.60*M + 0.20*B + 0.15*S + 0.05*G      (every input is 0-100)

Risk bands use half-open intervals (lower bound excluded, upper included):
    Low       0  <= R <= 30   -> auto-approve
    Medium    30 <  R <= 60   -> OTP verification
    High      60 <  R <= 85   -> analyst review
    Critical  85 <  R <= 100  -> freeze account

Override rules (they can only raise the level, never lower it):
    M >= 57.23                         -> at least High
    M >= 90 and (B >= 80 or S >= 40)   -> Critical

Why these values (chosen with scripts/tune_risk.py on the VALIDATION split,
results saved in models/metrics.json["risk_bands"]):
  - The first version (0.40/0.25/0.20/0.15, no overrides) sent only 49% of
    validation frauds to High or Critical, although the model alone (M)
    catches about 90%: the weaker scores pulled R down.
  - How well each score separates fraud on validation (PR-AUC, random = 0.006):
    M 0.95, B 0.24, S 0.10, G 0.007. So M gets most of the weight and G,
    which is close to random on this dataset, gets 5%.
  - 57.23 is the XGBoost decision threshold picked on validation in
    ml/train.py (models/metrics.json["xgboost"]["threshold"] x 100).
  - Validation result: 87.7% of frauds High or Critical (32.2% Critical),
    0.05% of genuine sent to review, 0.17% of genuine asked for OTP.
  - Test result (reported once): 84.2% of frauds High or Critical (31.5%
    Critical), 0.045% of genuine sent to review, 0.17% asked for OTP.
    With the first version: 46.8% and 0%.
  - About 11% of frauds still end up Low: the model gives them a low M, and no
    combination rule can fix that. Improving recall needs a better model.
"""

# Weight of each component score. They add up to 1.0.
WEIGHTS = {
    "M": 0.60,  # XGBoost model score
    "B": 0.20,  # Isolation Forest anomaly score
    "S": 0.15,  # Sequence / velocity score
    "G": 0.05,  # Graph score (close to random on this dataset, see ml/graph_engine.py)
}

# Extra rules on top of the weighted sum (None = no overrides). Chosen with
# scripts/tune_risk.py; see the docstring at the top of this file.
OVERRIDES = {
    # The model is confident it is fraud (its own decision threshold, chosen on
    # validation in ml/train.py) -> at least analyst review.
    "high_if_m_at_least": 57.23,
    # Very confident AND (very unusual OR a burst of payments) -> freeze.
    "critical_if": {"m_at_least": 90, "b_at_least": 80, "s_at_least": 40},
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


LEVEL_ORDER = ["Low", "Medium", "High", "Critical"]
ACTIONS = {level: action for _, level, action in RISK_BANDS}


def apply_overrides(level: str, scores: dict) -> str:
    """Raise the level when the override rules say so (never lowers it)."""
    if not OVERRIDES:
        return level
    m, b, s = (_clamp(scores[key]) for key in ("M", "B", "S"))

    if m >= OVERRIDES["high_if_m_at_least"]:
        level = max(level, "High", key=LEVEL_ORDER.index)

    critical = OVERRIDES["critical_if"]
    if m >= critical["m_at_least"] and (b >= critical["b_at_least"] or s >= critical["s_at_least"]):
        level = "Critical"
    return level


def compute_risk_score(scores: dict) -> dict:
    """
    Combine the four component scores into one Dynamic Risk Score.

    Args:
        scores: {"M": float, "B": float, "S": float, "G": float}, each 0-100.

    Returns:
        {"R": float, "level": str, "action": str}
        R is always the weighted sum. level/action can be raised by OVERRIDES.
    """
    missing = [key for key in WEIGHTS if key not in scores]
    if missing:
        raise ValueError(f"Missing component scores: {missing}")

    risk_score = sum(weight * _clamp(scores[key]) for key, weight in WEIGHTS.items())
    risk_score = round(risk_score, 2)

    level, _ = get_risk_band(risk_score)
    level = apply_overrides(level, scores)
    return {"R": risk_score, "level": level, "action": ACTIONS[level]}

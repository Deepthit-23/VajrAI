"""
Contract tests: every ML module must return the agreed keys and types.

If a member changes a function's output shape, these tests fail early,
before the API or the dashboard breaks.
"""

import pytest

from ml.explain import explain
from ml.features import transform_raw_transaction
from ml.models import evaluate_scores
from ml.risk import OVERRIDES, WEIGHTS, compute_risk_score, get_risk_band

SAMPLE_RAW = {
    "transaction_id": "TXN_TEST",
    "account_id": "ACC1001",
    "receiver_id": "ACC2002",
    "amount": 12500.0,
    "timestamp": "2026-10-05T02:15:00",
    "merchant_category": "electronics",
    "channel": "online",
}


def test_features_contract():
    features = transform_raw_transaction(SAMPLE_RAW)
    expected = {
        "transaction_id", "account_id", "receiver_id", "amount", "hour",
        "is_night", "amount_to_avg_ratio", "txn_count_last_1h",
        "merchant_category", "channel",
    }
    assert isinstance(features, dict)
    assert expected.issubset(features.keys())
    assert isinstance(features["amount"], float)


def test_models_contract():
    scores = evaluate_scores(transform_raw_transaction(SAMPLE_RAW))
    assert set(scores.keys()) == {"M", "B", "S", "G"}
    for value in scores.values():
        assert isinstance(value, float)
        assert 0 <= value <= 100


def test_risk_contract():
    result = compute_risk_score({"M": 50, "B": 50, "S": 50, "G": 50})
    assert set(result.keys()) == {"R", "level", "action"}
    assert result["R"] == 50.0
    assert result["level"] == "Medium"


@pytest.mark.parametrize(
    "score, level",
    [
        (0, "Low"),
        (30, "Low"),          # 30 is still Low (upper bound included)
        (30.01, "Medium"),
        (60, "Medium"),
        (60.01, "High"),
        (85, "High"),
        (85.01, "Critical"),
        (100, "Critical"),
    ],
)
def test_risk_band_boundaries(score, level):
    # The bands alone (overrides are tested separately below).
    assert get_risk_band(score)[0] == level


def test_weights_sum_to_one():
    assert abs(sum(WEIGHTS.values()) - 1.0) < 1e-9


def test_r_is_weighted_sum():
    scores = {"M": 10, "B": 20, "S": 30, "G": 40}
    expected = round(sum(WEIGHTS[k] * v for k, v in scores.items()), 2)
    assert compute_risk_score(scores)["R"] == expected


def test_confident_model_gives_at_least_high():
    # Low R, but the model is above its own decision threshold.
    m = OVERRIDES["high_if_m_at_least"]
    result = compute_risk_score({"M": m, "B": 0, "S": 0, "G": 0})
    assert result["R"] <= 60
    assert result["level"] == "High"
    assert result["action"] == "analyst_review"


def test_model_just_below_threshold_is_not_raised():
    m = OVERRIDES["high_if_m_at_least"] - 0.01
    assert compute_risk_score({"M": m, "B": 0, "S": 0, "G": 0})["level"] != "High"


@pytest.mark.parametrize("b, s", [(80, 0), (0, 40)])
def test_critical_override(b, s):
    rule = OVERRIDES["critical_if"]
    result = compute_risk_score({"M": rule["m_at_least"], "B": b, "S": s, "G": 0})
    assert result["level"] == "Critical"
    assert result["action"] == "freeze_account"


def test_confident_model_without_anomaly_or_burst_is_not_critical():
    result = compute_risk_score({"M": 99, "B": 79, "S": 39, "G": 0})
    assert result["level"] == "High"


def test_overrides_never_lower_the_level():
    assert compute_risk_score({"M": 0, "B": 100, "S": 100, "G": 100})["level"] in {"Medium", "High", "Critical"}
    assert compute_risk_score({"M": 100, "B": 100, "S": 100, "G": 100})["level"] == "Critical"


def test_risk_missing_key_raises():
    with pytest.raises(ValueError):
        compute_risk_score({"M": 10, "B": 10, "S": 10})


def test_explain_contract():
    features = transform_raw_transaction(SAMPLE_RAW)
    scores = evaluate_scores(features)
    result = explain(features, scores)
    assert set(result.keys()) == {"top_drivers", "summary"}
    assert isinstance(result["summary"], str)
    for driver in result["top_drivers"]:
        assert {"feature", "value", "impact"} == set(driver.keys())

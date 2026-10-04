"""
Contract tests: every ML module must return the agreed keys and types.

If a member changes a function's output shape, these tests fail early,
before the API or the dashboard breaks.
"""

import pytest

from ml.explain import explain
from ml.features import transform_raw_transaction
from ml.models import evaluate_scores
from ml.risk import compute_risk_score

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
    # Equal inputs make R equal to that same value, since weights sum to 1.
    result = compute_risk_score({"M": score, "B": score, "S": score, "G": score})
    assert result["level"] == level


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

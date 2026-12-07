"""
Tests for real SHAP explainability in ml/explain.py.
"""

import json

from ml import explain as explain_mod
from ml.features import transform_raw_transaction


SUSPICIOUS_TXN = {
    "transaction_id": "TXN_SUSP",
    "account_id": "ACC1001",
    "receiver_id": "ACC2002",
    "amount": 1250.0,
    "timestamp": "2026-10-05T02:15:00",
    "merchant_category": "shopping_net",
    "channel": "online",
    "customer_age": 26,
    "gender": "M",
    "city_pop": 850000,
    "customer_lat": 17.385,
    "customer_long": 78.4867,
    "merchant_lat": 19.076,
    "merchant_long": 72.8777,
}

NORMAL_TXN = {
    "transaction_id": "TXN_NORM",
    "account_id": "ACC1004",
    "receiver_id": "ACC1005",
    "amount": 45.0,
    "timestamp": "2026-10-05T14:30:00",
    "merchant_category": "grocery_pos",
    "channel": "pos",
    "customer_age": 34,
    "gender": "F",
    "city_pop": 150000,
    "customer_lat": 17.385,
    "customer_long": 78.4867,
    "merchant_lat": 17.392,
    "merchant_long": 78.491,
}


def test_shap_drivers_use_plain_python_types_and_vary_by_transaction(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'shap.db'}")

    susp_drivers = explain_mod.get_shap_drivers(transform_raw_transaction(SUSPICIOUS_TXN))
    norm_drivers = explain_mod.get_shap_drivers(transform_raw_transaction(NORMAL_TXN))

    assert len(susp_drivers) == 3
    assert len(norm_drivers) == 3
    assert susp_drivers != norm_drivers

    susp_features = [d["feature"] for d in susp_drivers]
    assert susp_features[0] in {"amt", "log_amt", "amount_to_avg_ratio_30d", "is_night", "hour"}
    assert any(f in {"is_night", "hour"} for f in susp_features)

    for driver in susp_drivers + norm_drivers:
        assert type(driver["feature"]) is str
        assert type(driver["value"]) in {int, float, str, type(None)}
        assert type(driver["impact"]) is float
    json.dumps(susp_drivers)
    json.dumps(norm_drivers)


def test_shap_drivers_fall_back_to_stub_when_model_missing(monkeypatch):
    monkeypatch.setattr(
        explain_mod,
        "_load_artifacts",
        lambda: {"feature_cols": None, "xgb_model": None, "iso_bundle": None},
    )
    drivers = explain_mod.get_shap_drivers(
        {"amount_to_avg_ratio": 5.0, "is_night": 1, "txn_count_last_1h": 1, "hour": 2}
    )
    assert [d["feature"] for d in drivers] == ["amount_to_avg_ratio", "is_night", "hour"]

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
    assert susp_features[0] in {"amount", "amount_to_avg_ratio_30d", "is_night", "hour"}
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


def test_drivers_group_amount_and_category_columns(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'group.db'}")
    features = transform_raw_transaction({**NORMAL_TXN, "amount": 450.0})
    drivers = explain_mod.get_shap_drivers(features, top_n=50)
    names = [d["feature"] for d in drivers]

    # No raw one-hot or duplicate amount columns: one bar per real-world fact.
    assert not any(n.startswith("category_") for n in names)
    assert "amt" not in names and "log_amt" not in names
    assert names.count("amount") == 1 and names.count("merchant_category") == 1

    by_name = {d["feature"]: d for d in drivers}
    assert by_name["amount"]["value"] == 450.0
    assert by_name["merchant_category"]["value"] == "grocery_pos"


def test_grouped_impacts_still_add_up_to_the_model_output(tmp_path, monkeypatch):
    import math

    import numpy as np

    from ml.models import _build_model_row, _load_artifacts

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'sum.db'}")
    features = transform_raw_transaction(SUSPICIOUS_TXN)
    artifacts = _load_artifacts()
    row = _build_model_row(features, artifacts["feature_cols"])
    explainer = explain_mod._get_explainer(artifacts["xgb_model"])

    grouped = explain_mod._group_drivers(
        artifacts["feature_cols"], explainer.shap_values(row)[0], row, features
    )
    margin = float(np.ravel(explainer.expected_value)[0]) + sum(d["impact"] for d in grouped)
    model_prob = artifacts["xgb_model"].predict_proba(row)[0, 1]
    assert math.isclose(1 / (1 + math.exp(-margin)), model_prob, abs_tol=1e-4)

"""
Tests for scripts/retrain.py. They check the data conversion only; the full
training run is too slow for tests and needs the dataset.
"""

import pandas as pd

from ml.train import build_features
from scripts.retrain import load_feedback, to_training_rows

FULL_TRANSACTION = {
    "transaction_id": "TXN1",
    "account_id": "ACC1",
    "receiver_id": "ACC2",
    "amount": 900.0,
    "timestamp": "2026-10-05T02:15:00",
    "merchant_category": "shopping_net",
    "customer_age": 40,
    "gender": "M",
    "city_pop": 120000,
    "customer_lat": 17.385,
    "customer_long": 78.4867,
    "merchant_lat": 19.076,
    "merchant_long": 72.8777,
    "is_fraud": 1,
}

MINIMAL_TRANSACTION = {
    "transaction_id": "TXN2",
    "account_id": "ACC1",
    "receiver_id": "ACC3",
    "amount": 50.0,
    "timestamp": "2026-10-05T02:45:00",
    "is_fraud": 0,
}


def test_to_training_rows_maps_api_fields_to_sparkov_columns():
    rows = to_training_rows(pd.DataFrame([FULL_TRANSACTION]))
    row = rows.iloc[0]

    assert row["cc_num"] == "ACC1"
    assert row["amt"] == 900.0
    assert row["trans_date_trans_time"] == "2026-10-05 02:15:00"
    assert row["category"] == "shopping_net"
    assert row["gender"] == "M"
    assert row["city_pop"] == 120000
    assert row["merch_lat"] == 19.076
    assert row["is_fraud"] == 1


def test_missing_optional_fields_get_defaults():
    row = to_training_rows(pd.DataFrame([MINIMAL_TRANSACTION])).iloc[0]

    assert row["category"] == "other"
    assert row["gender"] == "F"
    assert row["city_pop"] == 50000
    # No locations at all -> zero distance, not a fake long one.
    assert (row["lat"], row["long"]) == (row["merch_lat"], row["merch_long"])


def test_training_rows_work_with_build_features():
    rows = to_training_rows(pd.DataFrame([FULL_TRANSACTION, MINIMAL_TRANSACTION]))
    features = build_features(rows).sort_values("ts").reset_index(drop=True)

    first, second = features.iloc[0], features.iloc[1]
    assert first["age"] == 40                       # dob -> age round trip
    assert first["gender"] == 1                     # "M" -> 1
    assert first["is_night"] == 1                   # 02:15
    assert 400 < first["distance_km"] < 700         # Hyderabad -> Mumbai
    assert first["category_shopping_net"] == 1
    assert second["txn_count_1h"] == 2              # same account, 30 min later
    assert second["time_delta_seconds"] == 1800


def test_load_feedback_keeps_latest_label(tmp_path, monkeypatch):
    from backend.app import database

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'retrain.db'}")
    database.init_db()

    raw = {k: v for k, v in FULL_TRANSACTION.items() if k != "is_fraud"}
    scores = {"M": 90.0, "B": 50.0, "S": 10.0, "G": 10.0}
    risk = {"R": 70.0, "level": "High", "action": "analyst_review"}
    database.save_prediction(raw, scores, risk, "summary")
    database.save_feedback("TXN1", "fraud")
    database.save_feedback("TXN1", "genuine")       # analyst changed their mind

    feedback = load_feedback()
    assert len(feedback) == 1
    assert feedback.iloc[0]["is_fraud"] == 0


def test_load_feedback_empty(tmp_path, monkeypatch):
    from backend.app import database

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'empty.db'}")
    database.init_db()
    assert load_feedback().empty

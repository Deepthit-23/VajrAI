"""
Unit tests for live feature engineering in ml/features.py.
"""

import json
import math
from pathlib import Path

from backend.app import database
from ml.features import DEFAULT_TIME_DELTA_SECONDS, haversine_km, transform_raw_transaction
from ml.models import evaluate_scores


def test_cold_start_and_missing_db_fallback(tmp_path, monkeypatch):
    missing_db = tmp_path / "does_not_exist.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{missing_db}")

    features = transform_raw_transaction(
        {
            "transaction_id": "TXN_COLD_1",
            "account_id": "ACC_COLD",
            "receiver_id": "ACC_REC",
            "amount": 500.0,
            "timestamp": "2026-10-05T22:15:00",
            "merchant_category": "shopping_net",
            "channel": "online",
            "customer_age": 29,
            "gender": "M",
            "city_pop": 250000,
            "customer_lat": 17.385,
            "customer_long": 78.4867,
            "merchant_lat": 19.076,
            "merchant_long": 72.8777,
        }
    )

    assert features["txn_count_1h"] == 1
    assert features["txn_count_last_1h"] == 1
    assert features["amount_to_avg_ratio_30d"] == 1.0
    assert features["amount_to_avg_ratio"] == 1.0
    assert features["time_delta_seconds"] == DEFAULT_TIME_DELTA_SECONDS
    assert features["is_night"] == 1
    assert features["hour"] == 22
    assert features["day_of_week"] == 0  # Monday
    assert features["age"] == 29.0
    assert features["gender"] == 1
    assert features["city_pop"] == 250000.0
    assert math.isclose(features["log_amt"], math.log1p(500.0), rel_tol=1e-5)
    assert math.isclose(
        features["distance_km"],
        haversine_km(17.385, 78.4867, 19.076, 72.8777),
        rel_tol=1e-4,
    )
    assert features["category_shopping_net"] == 1
    assert features["category_grocery_pos"] == 0


def test_live_history_rolling_features_from_sqlite(tmp_path, monkeypatch):
    db_file = tmp_path / "live_features.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    database.init_db()

    dummy_scores = {"M": 10.0, "B": 10.0, "S": 10.0, "G": 10.0}
    dummy_risk = {"R": 10.0, "level": "Low", "action": "auto_approve"}

    # Prior transaction outside 30-day window (should be ignored for 30d avg & 1h count)
    database.save_prediction(
        {
            "transaction_id": "TXN_OLD",
            "account_id": "ACC_LIVE",
            "receiver_id": "ACC_R1",
            "amount": 50000.0,
            "timestamp": "2026-08-20T10:00:00",
        },
        dummy_scores,
        dummy_risk,
        "old",
    )
    # Two prior transactions within both 1h and 30d windows
    database.save_prediction(
        {
            "transaction_id": "TXN_1",
            "account_id": "ACC_LIVE",
            "receiver_id": "ACC_R2",
            "amount": 1000.0,
            "timestamp": "2026-10-05T10:00:00",
        },
        dummy_scores,
        dummy_risk,
        "p1",
    )
    database.save_prediction(
        {
            "transaction_id": "TXN_2",
            "account_id": "ACC_LIVE",
            "receiver_id": "ACC_R3",
            "amount": 3000.0,
            "timestamp": "2026-10-05T10:20:00",
        },
        dummy_scores,
        dummy_risk,
        "p2",
    )

    features = transform_raw_transaction(
        {
            "transaction_id": "TXN_3",
            "account_id": "ACC_LIVE",
            "receiver_id": "ACC_R4",
            "amount": 4000.0,
            "timestamp": "2026-10-05T10:35:00",
            "merchant_category": "other",
            "channel": "online",
        }
    )

    assert features["txn_count_1h"] == 3
    assert features["txn_count_last_1h"] == 3
    assert features["amount_to_avg_ratio_30d"] == 2.0
    assert features["amount_to_avg_ratio"] == 2.0
    assert features["time_delta_seconds"] == 900.0
    assert features["is_night"] == 0


def test_features_align_with_trained_feature_columns(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'empty.db'}")
    cols_path = Path(__file__).resolve().parents[1] / "models" / "feature_columns.json"
    trained_cols = json.loads(cols_path.read_text(encoding="utf-8"))

    features = transform_raw_transaction(
        {
            "transaction_id": "TXN_COLS",
            "account_id": "ACC_COLS",
            "receiver_id": "ACC_REC",
            "amount": 250.0,
            "timestamp": "2026-10-05T14:00:00",
            "merchant_category": "food_dining",
        }
    )

    for col in trained_cols:
        assert col in features

    scores = evaluate_scores(features)
    assert set(scores.keys()) == {"M", "B", "S", "G"}
    assert all(0.0 <= v <= 100.0 for v in scores.values())

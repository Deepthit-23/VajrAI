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


def _save(tid, account, amount, timestamp):
    database.save_prediction(
        {"transaction_id": tid, "account_id": account, "receiver_id": "R",
         "amount": amount, "timestamp": timestamp},
        {"M": 1.0, "B": 1.0, "S": 1.0, "G": 1.0},
        {"R": 1.0, "level": "Low", "action": "auto_approve"},
        "",
    )


def test_only_old_history_still_gives_time_delta(tmp_path, monkeypatch):
    # The previous transaction is 40 days old: outside the 30-day window, but
    # time_delta_seconds must still be measured from it (as in training).
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'old.db'}")
    database.init_db()
    _save("OLD", "ACC_OLD", 999.0, "2026-08-26T10:00:00")

    features = transform_raw_transaction(
        {"transaction_id": "NEW", "account_id": "ACC_OLD", "receiver_id": "R",
         "amount": 100.0, "timestamp": "2026-10-05T10:00:00"}
    )
    assert features["txn_count_1h"] == 1
    assert features["amount_to_avg_ratio_30d"] == 1.0
    assert features["time_delta_seconds"] == 40 * 86400


def test_timezone_aware_timestamps_compare_correctly(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'tz.db'}")
    database.init_db()
    # 10:00 in India (+05:30) is 04:30 UTC.
    _save("TZ1", "ACC_TZ", 100.0, "2026-10-05T10:00:00+05:30")

    features = transform_raw_transaction(
        {"transaction_id": "TZ2", "account_id": "ACC_TZ", "receiver_id": "R",
         "amount": 100.0, "timestamp": "2026-10-05T04:40:00Z"}
    )
    assert features["time_delta_seconds"] == 600
    assert features["txn_count_1h"] == 2


def test_init_db_backfills_timestamps_of_old_rows(tmp_path, monkeypatch):
    import sqlite3

    db_file = tmp_path / "before_txn_timestamp.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    database.init_db()
    _save("P1", "ACC_BF", 500.0, "2026-10-05T10:00:00")

    # Simulate a database from before txn_timestamp existed.
    conn = sqlite3.connect(db_file)
    conn.execute("DROP INDEX idx_predictions_account_time")
    conn.execute("DROP INDEX idx_predictions_receiver_time")
    conn.execute("ALTER TABLE predictions DROP COLUMN txn_timestamp")
    conn.commit()
    conn.close()

    database.init_db()
    features = transform_raw_transaction(
        {"transaction_id": "P2", "account_id": "ACC_BF", "receiver_id": "R",
         "amount": 1000.0, "timestamp": "2026-10-05T10:30:00"}
    )
    assert features["txn_count_1h"] == 2
    assert features["amount_to_avg_ratio_30d"] == 2.0
    assert features["time_delta_seconds"] == 1800


def test_history_lookup_does_not_slow_down_with_long_history(tmp_path, monkeypatch):
    import time

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'long.db'}")
    database.init_db()

    # 2,000 old transactions (more than 30 days back) plus a few recent ones.
    with database.get_connection() as conn:
        conn.executemany(
            "INSERT INTO predictions (transaction_id, account_id, receiver_id, amount, "
            "risk_level, txn_timestamp) VALUES (?, 'ACC_LONG', 'R', 50.0, 'Low', ?)",
            [(f"H{i}", f"2025-{1 + i % 12:02d}-{1 + i % 28:02d}T10:00:00.000000") for i in range(2000)],
        )
    for i in range(5):
        _save(f"RECENT{i}", "ACC_LONG", 100.0, f"2026-10-0{i + 1}T10:00:00")

    raw = {"transaction_id": "NOW", "account_id": "ACC_LONG", "receiver_id": "R",
           "amount": 200.0, "timestamp": "2026-10-06T10:00:00"}
    start = time.perf_counter()
    for _ in range(50):
        features = transform_raw_transaction(raw)
    per_call_ms = (time.perf_counter() - start) / 50 * 1000

    assert features["amount_to_avg_ratio_30d"] == 2.0   # only the 5 recent rows
    assert per_call_ms < 20, f"history lookup took {per_call_ms:.1f} ms"

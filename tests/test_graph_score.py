"""
Tests for the live graph score G in ml/graph_engine.py.
"""

import pytest

from backend.app import database
from ml.graph_engine import compute_graph_score, graph_score_from_stats, m_flag_threshold


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'graph.db'}")
    database.init_db()


def _pay(tid, payer, receiver, timestamp, m_score=1.0):
    database.save_prediction(
        {"transaction_id": tid, "account_id": payer, "receiver_id": receiver,
         "amount": 100.0, "timestamp": timestamp},
        {"M": m_score, "B": 1.0, "S": 1.0, "G": 1.0},
        {"R": 1.0, "level": "Low", "action": "auto_approve"},
        "",
    )


def test_formula():
    assert graph_score_from_stats(fan_in=1, flagged=0, prior_count=0) == 0.0
    assert graph_score_from_stats(fan_in=5, flagged=0, prior_count=10) == 50.0   # max fan-in
    assert graph_score_from_stats(fan_in=50, flagged=0, prior_count=10) == 50.0  # capped
    assert graph_score_from_stats(fan_in=1, flagged=8, prior_count=8) == 40.0    # 8 / (8 + 2)
    assert graph_score_from_stats(fan_in=5, flagged=8, prior_count=8) == 90.0


def test_new_receiver_scores_zero(db):
    assert compute_graph_score("PAYER", "NEW_RECEIVER", "2026-10-05T10:00:00") == 0.0


def test_many_payers_in_one_hour_raise_g(db):
    for i in range(4):
        _pay(f"T{i}", f"PAYER_{i}", "MULE", f"2026-10-05T10:{i * 10:02d}:00")

    # 4 earlier payers + this one = 5 different payers within the hour.
    g = compute_graph_score("PAYER_NEW", "MULE", "2026-10-05T10:45:00")
    assert g == 50.0


def test_payers_older_than_one_hour_do_not_count_for_fan_in(db):
    for i in range(4):
        _pay(f"T{i}", f"PAYER_{i}", "SHOP", "2026-10-05T07:00:00")

    g = compute_graph_score("PAYER_NEW", "SHOP", "2026-10-05T10:00:00")
    assert g == 0.0          # same payers 3 hours ago: no fan-in, nothing flagged


def test_flagged_payments_raise_g(db):
    threshold = m_flag_threshold()
    for i in range(8):
        _pay(f"F{i}", "SAME_PAYER", "RISKY_SHOP", f"2026-10-0{1 + i % 4}T10:00:00",
             m_score=threshold + 1)

    g = compute_graph_score("SAME_PAYER", "RISKY_SHOP", "2026-10-05T10:00:00")
    assert g == 40.0         # 8 of 8 flagged -> 8 / 10 * 50


def test_future_payments_are_ignored(db):
    _pay("LATER", "PAYER_1", "SHOP", "2026-10-05T12:00:00", m_score=99.0)
    assert compute_graph_score("PAYER_2", "SHOP", "2026-10-05T10:00:00") == 0.0


def test_g_reaches_the_api_scores(db):
    from ml.features import transform_raw_transaction
    from ml.models import evaluate_scores

    for i in range(4):
        _pay(f"T{i}", f"PAYER_{i}", "MULE", f"2026-10-05T10:{i * 10:02d}:00")
    features = transform_raw_transaction(
        {"transaction_id": "NOW", "account_id": "PAYER_NEW", "receiver_id": "MULE",
         "amount": 100.0, "timestamp": "2026-10-05T10:45:00",
         "merchant_category": "shopping_net"}
    )
    assert evaluate_scores(features)["G"] == 50.0

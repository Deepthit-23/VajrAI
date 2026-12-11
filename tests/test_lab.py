"""
Tests for scoring without saving: /simulate, /terrain, /attack, /replay, and
the review status in /alerts.
"""

import os

os.environ["DATABASE_URL"] = "sqlite:///./test_fraud.db"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.app import database  # noqa: E402
from backend.app.main import app  # noqa: E402
from ml.features import transform_raw_transaction  # noqa: E402
from ml.lab import score_batch  # noqa: E402
from ml.models import evaluate_scores  # noqa: E402
from ml.risk import compute_risk_score  # noqa: E402

API = "/api/v1"
LAB = {"amount": 980, "hour": 23, "merchant_category": "shopping_net", "usual_spend": 60}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _transaction(n, **changes):
    return {
        "transaction_id": f"LAB{n}", "account_id": f"LAB_ACC{n}", "receiver_id": f"LAB_SHOP{n}",
        "amount": 980.0, "timestamp": "2026-10-05T23:15:00",
        "merchant_category": "shopping_net", **changes,
    }


def _row_count():
    with database.get_connection() as conn:
        return conn.execute("SELECT COUNT(*) FROM predictions").fetchone()[0]


@pytest.mark.parametrize("changes", [
    {}, {"amount": 12.5, "merchant_category": "gas_transport"},
    {"amount": 310, "merchant_category": "grocery_pos", "customer_age": 71, "gender": "M"},
])
def test_batch_scoring_matches_live_scoring(client, changes):
    """The lab must never drift away from what /predict-fraud would say."""
    features = transform_raw_transaction(_transaction("MATCH", **changes))
    live = evaluate_scores(features)
    batch = score_batch([features], [live["G"]])[0]
    for key in "MBSG":
        assert batch["scores"][key] == pytest.approx(live[key], abs=0.02)
    assert batch["risk_level"] == compute_risk_score(live)["level"]


def test_simulate_explains_and_saves_nothing(client):
    before = _row_count()
    body = client.post(f"{API}/simulate", json=LAB).json()
    assert body["risk_level"] in {"High", "Critical"}
    assert body["top_drivers"]
    assert _row_count() == before


def test_every_flip_really_flips_the_decision(client):
    body = client.post(f"{API}/simulate", json=LAB).json()
    assert body["flips"]
    for flip in body["flips"]:
        changed = client.post(f"{API}/simulate", json={**LAB, flip["field"]: flip["value"]}).json()
        assert changed["risk_level"] not in {"High", "Critical"}, flip


def test_terrain_shape(client):
    body = client.post(f"{API}/terrain", json=LAB).json()
    assert len(body["risk"]) == 24
    assert all(len(row) == len(body["amounts"]) for row in body["risk"])


def test_simulate_rejects_bad_input(client):
    assert client.post(f"{API}/simulate", json={**LAB, "hour": 24}).status_code == 422


def test_attack_stops_when_the_card_is_frozen(client):
    payments = [{"amount": 1000, "merchant_category": "grocery_pos"}] * 8
    body = client.post(f"{API}/attack", json={"start_hour": 23, "payments": payments}).json()
    assert body["frozen"] is True
    assert body["steps"][-1]["outcome"] == "frozen"
    assert len(body["steps"]) < 8


def test_attack_counts_only_paid_money(client):
    payments = [{"amount": 200, "merchant_category": "grocery_pos"}] * 3
    body = client.post(f"{API}/attack", json={"start_hour": 14, "payments": payments}).json()
    paid = sum(s["amount"] for s in body["steps"] if s["outcome"] == "paid")
    assert body["stolen"] == paid


def test_attack_is_limited_to_eight_payments(client):
    payments = [{"amount": 5, "merchant_category": "travel"}] * 9
    assert client.post(f"{API}/attack", json={"start_hour": 1, "payments": payments}).status_code == 422


def test_replay_info_and_stream(client):
    info = client.get(f"{API}/replay").json()
    assert info["summary"]["frauds_held"] <= info["summary"]["frauds"]
    rows = client.get(f"{API}/replay/stream", params={"offset": 0, "limit": 5}).json()
    assert len(rows) == 5
    assert all(isinstance(r["is_fraud"], bool) and r["scores"] for r in rows)
    assert [r["timestamp"] for r in rows] == sorted(r["timestamp"] for r in rows)
    past_end = client.get(f"{API}/replay/stream", params={"offset": info["stream_size"]}).json()
    assert past_end == []


def test_replay_has_no_personal_fields(client):
    row = client.get(f"{API}/replay/stream", params={"limit": 1}).json()[0]
    assert not {"first", "last", "street", "cc_num", "dob"} & set(row)


def test_duel_returns_the_asked_number_of_rounds(client):
    assert len(client.get(f"{API}/replay/duel", params={"rounds": 6}).json()) == 6


def test_alerts_show_latest_review(client):
    client.post(f"{API}/predict-fraud", json=_transaction("REVIEW"))

    def find(**params):
        rows = client.get(f"{API}/alerts", params={"include_low": True, "limit": 500, **params}).json()
        return next((r for r in rows if r["transaction_id"] == "LABREVIEW"), None)

    assert find()["review_label"] is None
    assert find(reviewed=False) is not None
    for label in ("fraud", "genuine"):
        client.post(f"{API}/feedback", json={"transaction_id": "LABREVIEW", "label": label})
    assert find()["review_label"] == "genuine"
    assert find()["reviewed_at"]
    assert find(reviewed=False) is None
    assert find(reviewed=True) is not None


def test_lab_reproduces_a_saved_case(client):
    """Opening a case on the risk terrain must show the score in the case file."""
    client.post(f"{API}/predict-fraud", json=_transaction("SAME1", account_id="LAB_SAME", amount=40))
    later = _transaction("SAME2", account_id="LAB_SAME", timestamp="2026-10-05T23:40:00")
    saved = client.post(f"{API}/predict-fraud", json=later).json()
    lab_input = client.get(f"{API}/lab-input/LABSAME2").json()
    again = client.post(f"{API}/simulate", json=lab_input).json()
    assert lab_input["payments_last_hour"] == 1
    assert again["risk_score"] == pytest.approx(saved["risk_score"], abs=0.05)
    assert again["risk_level"] == saved["risk_level"]
    assert client.get(f"{API}/lab-input/NOPE").status_code == 404

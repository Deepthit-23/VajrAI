"""
API tests using FastAPI's TestClient (no running server needed).
"""

import os

import pytest

# Use a separate database file so tests never touch the real fraud.db.
# This must be set before the app is imported.
os.environ["DATABASE_URL"] = "sqlite:///./test_fraud.db"

# Start every test run from an empty database, so rows from an earlier run
# (e.g. graph transfers) are not counted twice.
if os.path.exists("test_fraud.db"):
    os.remove("test_fraud.db")

from fastapi.testclient import TestClient  # noqa: E402

from backend.app.main import app  # noqa: E402

SAMPLE_TRANSACTION = {
    "transaction_id": "TXN_API_TEST",
    "account_id": "ACC1001",
    "receiver_id": "ACC2002",
    "amount": 12500.0,
    "timestamp": "2026-10-05T02:15:00",
    "merchant_category": "shopping_net",
    "channel": "online",
}


def test_predict_fraud_returns_valid_response():
    # Using "with" runs the startup code, which creates the tables.
    with TestClient(app) as client:
        response = client.post("/api/v1/predict-fraud", json=SAMPLE_TRANSACTION)

    assert response.status_code == 200
    body = response.json()
    assert body["transaction_id"] == "TXN_API_TEST"
    assert set(body["scores"].keys()) == {"M", "B", "S", "G"}
    assert 0 <= body["risk_score"] <= 100
    assert body["risk_level"] in {"Low", "Medium", "High", "Critical"}
    assert isinstance(body["summary"], str)


def test_predict_fraud_rejects_bad_input():
    with TestClient(app) as client:
        response = client.post("/api/v1/predict-fraud", json={"amount": -5})
    assert response.status_code == 422


def test_feedback_after_prediction():
    with TestClient(app) as client:
        client.post("/api/v1/predict-fraud", json=SAMPLE_TRANSACTION)
        response = client.post(
            "/api/v1/feedback",
            json={"transaction_id": "TXN_API_TEST", "label": "fraud"},
        )
    assert response.status_code == 200
    assert response.json()["status"] == "saved"


def test_alerts_include_top_drivers():
    with TestClient(app) as client:
        predicted = client.post(
            "/api/v1/predict-fraud",
            json={**SAMPLE_TRANSACTION, "transaction_id": "TXN_DRIVERS"},
        ).json()
        alerts = client.get("/api/v1/alerts", params={"include_low": True}).json()

    alert = next(a for a in alerts if a["transaction_id"] == "TXN_DRIVERS")
    assert alert["top_drivers"] == predicted["top_drivers"]


def test_init_db_adds_top_drivers_column_to_old_database(tmp_path, monkeypatch):
    import sqlite3

    from backend.app import database

    # A predictions table as it was before top_drivers_json existed.
    db_file = tmp_path / "old.db"
    conn = sqlite3.connect(db_file)
    conn.execute(
        "CREATE TABLE predictions (id INTEGER PRIMARY KEY, transaction_id TEXT, "
        "account_id TEXT, receiver_id TEXT, amount REAL, risk_score REAL, "
        "risk_level TEXT, action TEXT, summary TEXT, created_at TEXT)"
    )
    conn.execute(
        "INSERT INTO predictions VALUES (1, 'OLD1', 'A', 'B', 10.0, 70.0, "
        "'High', 'analyst_review', 'old row', '2026-01-01')"
    )
    conn.commit()
    conn.close()

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    database.init_db()

    alerts = database.get_alerts(["High"])
    assert alerts[0]["transaction_id"] == "OLD1"
    assert alerts[0]["top_drivers"] == []


def _transfer(txn_id, sender, receiver, amount):
    return {**SAMPLE_TRANSACTION, "transaction_id": txn_id,
            "account_id": sender, "receiver_id": receiver, "amount": amount}


def test_graph_endpoint():
    # GA -> GB twice, GC -> GA, and GB -> GD (two hops away from GA).
    with TestClient(app) as client:
        for txn in [
            _transfer("TXN_G1", "GA", "GB", 100.0),
            _transfer("TXN_G2", "GA", "GB", 50.0),
            _transfer("TXN_G3", "GC", "GA", 20.0),
            _transfer("TXN_G4", "GB", "GD", 10.0),
        ]:
            assert client.post("/api/v1/predict-fraud", json=txn).status_code == 200

        depth1 = client.get("/api/v1/graph/GA").json()
        depth2 = client.get("/api/v1/graph/GA", params={"depth": 2}).json()

    assert depth1["account_id"] == "GA"
    nodes = {n["id"]: n for n in depth1["nodes"]}
    assert set(nodes) == {"GA", "GB", "GC"}
    assert nodes["GA"]["is_center"] and not nodes["GB"]["is_center"]
    assert all(0 <= n["risk"] <= 100 for n in nodes.values())

    edges = {(e["source"], e["target"]): e for e in depth1["edges"]}
    assert set(edges) == {("GA", "GB"), ("GC", "GA")}
    assert edges[("GA", "GB")]["amount"] == 150.0
    assert edges[("GA", "GB")]["count"] == 2

    assert {n["id"] for n in depth2["nodes"]} == {"GA", "GB", "GC", "GD"}


def test_graph_unknown_account_returns_404():
    with TestClient(app) as client:
        response = client.get("/api/v1/graph/NO_SUCH_ACCOUNT")
    assert response.status_code == 404


def test_graph_rejects_bad_depth():
    with TestClient(app) as client:
        response = client.get("/api/v1/graph/GA", params={"depth": 3})
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# /predict-fraud input validation
# ---------------------------------------------------------------------------

FULL_TRANSACTION = {
    **SAMPLE_TRANSACTION,
    "transaction_id": "TXN_FULL",
    "customer_age": 34,
    "gender": "F",
    "city_pop": 150000,
    "customer_lat": 17.385,
    "customer_long": 78.4867,
    "merchant_lat": 19.076,
    "merchant_long": 72.8777,
}


def test_predict_fraud_accepts_all_optional_fields():
    with TestClient(app) as client:
        response = client.post("/api/v1/predict-fraud", json=FULL_TRANSACTION)
    assert response.status_code == 200
    assert response.json()["transaction_id"] == "TXN_FULL"


def test_predict_fraud_rejects_invalid_gender():
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/predict-fraud", json={**FULL_TRANSACTION, "gender": "X"}
        )
    assert response.status_code == 422


def test_predict_fraud_rejects_out_of_range_location():
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/predict-fraud", json={**FULL_TRANSACTION, "customer_lat": 200}
        )
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# /alerts
# ---------------------------------------------------------------------------

def _save_scored(transaction_id, level, risk_score):
    """Store a prediction with a fixed risk level (the models decide it otherwise)."""
    from backend.app import database

    database.save_prediction(
        {**SAMPLE_TRANSACTION, "transaction_id": transaction_id},
        {"M": 1.0, "B": 1.0, "S": 1.0, "G": 1.0},
        {"R": risk_score, "level": level, "action": "auto_approve"},
        "test row",
    )


def test_alerts_hide_low_risk_by_default():
    with TestClient(app) as client:
        _save_scored("TXN_LOW", "Low", 5.0)
        _save_scored("TXN_HIGH", "High", 75.0)
        default = client.get("/api/v1/alerts", params={"limit": 500}).json()
        with_low = client.get(
            "/api/v1/alerts", params={"include_low": True, "limit": 500}
        ).json()

    default_ids = {a["transaction_id"] for a in default}
    assert "TXN_HIGH" in default_ids
    assert "TXN_LOW" not in default_ids
    assert all(a["risk_level"] != "Low" for a in default)
    assert "TXN_LOW" in {a["transaction_id"] for a in with_low}


def test_alerts_limit():
    with TestClient(app) as client:
        _save_scored("TXN_LIMIT_1", "High", 70.0)
        _save_scored("TXN_LIMIT_2", "High", 71.0)
        response = client.get("/api/v1/alerts", params={"limit": 1})
    assert response.status_code == 200
    assert len(response.json()) == 1


def test_alerts_newest_first():
    with TestClient(app) as client:
        _save_scored("TXN_OLDER", "Critical", 90.0)
        _save_scored("TXN_NEWER", "Critical", 91.0)
        alerts = client.get("/api/v1/alerts", params={"limit": 2}).json()
    assert [a["transaction_id"] for a in alerts] == ["TXN_NEWER", "TXN_OLDER"]


def test_alerts_rejects_bad_limit():
    with TestClient(app) as client:
        assert client.get("/api/v1/alerts", params={"limit": 0}).status_code == 422
        assert client.get("/api/v1/alerts", params={"limit": 501}).status_code == 422


def test_alerts_include_review_label_after_feedback():
    with TestClient(app) as client:
        _save_scored("TXN_REV_1", "High", 75.0)
        before = client.get("/api/v1/alerts", params={"limit": 500}).json()
        row_before = next(a for a in before if a["transaction_id"] == "TXN_REV_1")
        assert row_before["review_label"] is None
        assert row_before["reviewed_at"] is None

        fb = client.post(
            "/api/v1/feedback",
            json={"transaction_id": "TXN_REV_1", "label": "fraud"},
        )
        assert fb.status_code == 200

        after = client.get("/api/v1/alerts", params={"limit": 500}).json()
        row_after = next(a for a in after if a["transaction_id"] == "TXN_REV_1")
        assert row_after["review_label"] == "fraud"
        assert isinstance(row_after["reviewed_at"], str) and row_after["reviewed_at"]


def test_alerts_return_latest_review_label():
    with TestClient(app) as client:
        _save_scored("TXN_REV_LATEST", "High", 78.0)
        client.post(
            "/api/v1/feedback",
            json={"transaction_id": "TXN_REV_LATEST", "label": "fraud"},
        )
        client.post(
            "/api/v1/feedback",
            json={"transaction_id": "TXN_REV_LATEST", "label": "genuine"},
        )
        alerts = client.get("/api/v1/alerts", params={"limit": 500}).json()

    matching = [a for a in alerts if a["transaction_id"] == "TXN_REV_LATEST"]
    assert len(matching) == 1
    assert matching[0]["review_label"] == "genuine"


def test_alerts_reviewed_filter():
    with TestClient(app) as client:
        _save_scored("TXN_REV_DONE", "High", 80.0)
        _save_scored("TXN_REV_PEND", "High", 81.0)
        client.post(
            "/api/v1/feedback",
            json={"transaction_id": "TXN_REV_DONE", "label": "fraud"},
        )
        pending = client.get(
            "/api/v1/alerts", params={"reviewed": False, "limit": 500}
        ).json()
        reviewed = client.get(
            "/api/v1/alerts", params={"reviewed": True, "limit": 500}
        ).json()

    pending_ids = {a["transaction_id"] for a in pending}
    reviewed_ids = {a["transaction_id"] for a in reviewed}
    assert "TXN_REV_PEND" in pending_ids
    assert "TXN_REV_DONE" not in pending_ids
    assert all(a["review_label"] is None for a in pending)
    assert "TXN_REV_DONE" in reviewed_ids
    assert "TXN_REV_PEND" not in reviewed_ids
    assert all(a["review_label"] in {"fraud", "genuine"} for a in reviewed)


# ---------------------------------------------------------------------------
# /feedback
# ---------------------------------------------------------------------------

def test_feedback_unknown_transaction_returns_404():
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/feedback",
            json={"transaction_id": "NEVER_SCORED", "label": "fraud"},
        )
    assert response.status_code == 404


def test_feedback_rejects_invalid_label():
    with TestClient(app) as client:
        client.post("/api/v1/predict-fraud", json=SAMPLE_TRANSACTION)
        response = client.post(
            "/api/v1/feedback",
            json={"transaction_id": "TXN_API_TEST", "label": "maybe"},
        )
    assert response.status_code == 422


def test_feedback_with_note_is_saved():
    from backend.app import database

    with TestClient(app) as client:
        client.post("/api/v1/predict-fraud", json=SAMPLE_TRANSACTION)
        response = client.post(
            "/api/v1/feedback",
            json={
                "transaction_id": "TXN_API_TEST",
                "label": "genuine",
                "analyst_note": "Customer confirmed the purchase.",
            },
        )
    assert response.json() == {
        "status": "saved",
        "transaction_id": "TXN_API_TEST",
        "label": "genuine",
    }
    with database.get_connection() as conn:
        row = conn.execute(
            "SELECT label, analyst_note FROM feedback ORDER BY id DESC LIMIT 1"
        ).fetchone()
    assert (row["label"], row["analyst_note"]) == ("genuine", "Customer confirmed the purchase.")


def test_health_check():
    with TestClient(app) as client:
        response = client.get("/")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_predict_fraud_requires_category():
    body = {k: v for k, v in SAMPLE_TRANSACTION.items() if k != "merchant_category"}
    with TestClient(app) as client:
        response = client.post("/api/v1/predict-fraud", json=body)
    assert response.status_code == 422


@pytest.mark.parametrize("category", ["other", "electronics", "GROCERY_POS", ""])
def test_predict_fraud_rejects_unknown_category(category):
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/predict-fraud",
            json={**SAMPLE_TRANSACTION, "merchant_category": category},
        )
    assert response.status_code == 422


def test_every_training_category_is_accepted():
    import json
    from pathlib import Path

    cols = json.loads(
        (Path(__file__).resolve().parents[1] / "models" / "feature_columns.json").read_text()
    )
    categories = [c.removeprefix("category_") for c in cols if c.startswith("category_")]
    assert len(categories) == 14
    with TestClient(app) as client:
        for i, category in enumerate(categories):
            response = client.post(
                "/api/v1/predict-fraud",
                json={**SAMPLE_TRANSACTION, "transaction_id": f"TXN_CAT_{i}",
                      "merchant_category": category},
            )
            assert response.status_code == 200, category


# ---------------------------------------------------------------------------
# Duplicate transaction IDs and invalid transactions
# ---------------------------------------------------------------------------

def _count_rows(transaction_id):
    from backend.app.database import get_connection

    with get_connection() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM predictions WHERE transaction_id = ?", (transaction_id,)
        ).fetchone()[0]


def test_same_transaction_id_twice_returns_409():
    body = {**SAMPLE_TRANSACTION, "transaction_id": "TXN_DUP"}
    with TestClient(app) as client:
        first = client.post("/api/v1/predict-fraud", json=body)
        second = client.post("/api/v1/predict-fraud", json=body)
        alerts = client.get("/api/v1/alerts", params={"include_low": True, "limit": 500}).json()

    assert first.status_code == 200
    assert second.status_code == 409
    assert second.json()["detail"] == "Transaction already scored"
    assert _count_rows("TXN_DUP") == 1
    assert sum(a["transaction_id"] == "TXN_DUP" for a in alerts) == 1


def test_save_prediction_rejects_duplicate_id():
    from backend.app import database

    with TestClient(app):
        _save_scored("TXN_DUP_DB", "High", 70.0)
        with pytest.raises(database.DuplicateTransactionError):
            _save_scored("TXN_DUP_DB", "High", 70.0)
    assert _count_rows("TXN_DUP_DB") == 1


def test_init_db_removes_old_duplicates(tmp_path, monkeypatch):
    """A database from before the unique rule keeps the first row of each ID."""
    import sqlite3

    from backend.app import database

    db = tmp_path / "old.db"
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE predictions (id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "transaction_id TEXT NOT NULL, account_id TEXT, receiver_id TEXT, amount REAL, "
        "score_m REAL, score_b REAL, score_s REAL, score_g REAL, risk_score REAL, "
        "risk_level TEXT, action TEXT, summary TEXT, transaction_json TEXT, "
        "created_at TEXT DEFAULT CURRENT_TIMESTAMP)"
    )
    for txn_id, summary in [("OLD1", "first"), ("OLD1", "second"), ("OLD2", "only")]:
        conn.execute(
            "INSERT INTO predictions (transaction_id, summary) VALUES (?, ?)",
            (txn_id, summary),
        )
    conn.commit()
    conn.close()

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db}")
    database.init_db()

    with database.get_connection() as conn:
        rows = conn.execute(
            "SELECT transaction_id, summary FROM predictions ORDER BY id"
        ).fetchall()
    assert [tuple(r) for r in rows] == [("OLD1", "first"), ("OLD2", "only")]


@pytest.mark.parametrize(
    "changes",
    [
        {"transaction_id": ""},
        {"transaction_id": "   "},
        {"account_id": ""},
        {"receiver_id": ""},
        {"receiver_id": "ACC1001"},          # same as account_id: paying yourself
        {"receiver_id": " ACC1001 "},        # the same after removing spaces
        {"timestamp": "2099-01-01T00:00:00"},
        {"timestamp": "2099-01-01T00:00:00+05:30"},
    ],
)
def test_predict_fraud_rejects_invalid_transaction(changes):
    body = {**SAMPLE_TRANSACTION, "transaction_id": "TXN_INVALID", **changes}
    with TestClient(app) as client:
        response = client.post("/api/v1/predict-fraud", json=body)
    assert response.status_code == 422
    assert _count_rows(body["transaction_id"].strip()) == 0


def test_predict_fraud_strips_spaces_from_ids():
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/predict-fraud",
            json={**SAMPLE_TRANSACTION, "transaction_id": "  TXN_SPACES  ",
                  "account_id": " ACC_S ", "receiver_id": " RCV_S "},
        )
    assert response.status_code == 200
    assert response.json()["transaction_id"] == "TXN_SPACES"
    assert _count_rows("TXN_SPACES") == 1


def test_predict_fraud_accepts_a_recent_timestamp():
    from datetime import datetime

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/predict-fraud",
            json={**SAMPLE_TRANSACTION, "transaction_id": "TXN_NOW",
                  "timestamp": datetime.now().isoformat(timespec="seconds")},
        )
    assert response.status_code == 200

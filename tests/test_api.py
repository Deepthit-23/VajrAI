"""
API tests using FastAPI's TestClient (no running server needed).
"""

import os

# Use a separate database file so tests never touch the real fraud.db.
# This must be set before the app is imported.
os.environ["DATABASE_URL"] = "sqlite:///./test_fraud.db"

from fastapi.testclient import TestClient  # noqa: E402

from backend.app.main import app  # noqa: E402

SAMPLE_TRANSACTION = {
    "transaction_id": "TXN_API_TEST",
    "account_id": "ACC1001",
    "receiver_id": "ACC2002",
    "amount": 12500.0,
    "timestamp": "2026-10-05T02:15:00",
    "merchant_category": "electronics",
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
        predicted = client.post("/api/v1/predict-fraud", json=SAMPLE_TRANSACTION).json()
        alerts = client.get("/api/v1/alerts", params={"include_low": True}).json()

    alert = next(a for a in alerts if a["transaction_id"] == "TXN_API_TEST")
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

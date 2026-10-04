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

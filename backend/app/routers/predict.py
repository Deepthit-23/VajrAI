"""
POST /api/v1/predict-fraud                                        Owner: Team Lead

Pipeline: features -> component scores -> risk score -> explanation -> save.
"""

from fastapi import APIRouter

from backend.app import database
from backend.app.schemas import PredictionOut, TransactionIn
from ml.explain import explain
from ml.features import transform_raw_transaction
from ml.models import evaluate_scores
from ml.risk import compute_risk_score

router = APIRouter()


@router.post("/predict-fraud", response_model=PredictionOut)
def predict_fraud(transaction: TransactionIn):
    raw = transaction.model_dump()

    features = transform_raw_transaction(raw)      # Member 1
    scores = evaluate_scores(features)             # Member 2
    risk = compute_risk_score(scores)              # Member 3
    explanation = explain(features, scores)        # Member 3

    database.save_prediction(
        raw, scores, risk, explanation["summary"], explanation["top_drivers"]
    )

    return PredictionOut(
        transaction_id=transaction.transaction_id,
        scores=scores,
        risk_score=risk["R"],
        risk_level=risk["level"],
        action=risk["action"],
        top_drivers=explanation["top_drivers"],
        summary=explanation["summary"],
    )

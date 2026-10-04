"""
POST /api/v1/feedback                                             Owner: Team Lead

Stores the analyst's "Confirm Fraud" / "Mark Genuine" decision.
scripts/retrain.py later uses these labels to retrain the models.
"""

from fastapi import APIRouter, HTTPException

from backend.app import database
from backend.app.schemas import FeedbackIn

router = APIRouter()


@router.post("/feedback")
def submit_feedback(feedback: FeedbackIn):
    if not database.prediction_exists(feedback.transaction_id):
        raise HTTPException(status_code=404, detail="Transaction not found")

    database.save_feedback(feedback.transaction_id, feedback.label, feedback.analyst_note)
    return {"status": "saved", "transaction_id": feedback.transaction_id, "label": feedback.label}

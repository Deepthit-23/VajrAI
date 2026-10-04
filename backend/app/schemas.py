"""
Pydantic models for API requests and responses.                  Owner: Team Lead

These are the shared contract between the backend, the ML modules and
the frontend. Change them only after the team agrees.
"""

from datetime import datetime
from typing import List, Literal, Optional, Union

from pydantic import BaseModel, Field

RiskLevel = Literal["Low", "Medium", "High", "Critical"]


class TransactionIn(BaseModel):
    """A raw transaction sent to /predict-fraud."""
    transaction_id: str = Field(..., examples=["TXN0001"])
    account_id: str = Field(..., examples=["ACC1001"])
    receiver_id: str = Field(..., examples=["ACC2002"])
    amount: float = Field(..., gt=0, examples=[12500.0])
    timestamp: datetime = Field(..., examples=["2026-10-05T02:15:00"])
    merchant_category: str = Field("other", examples=["electronics"])
    channel: str = Field("online", examples=["online"])


class ComponentScores(BaseModel):
    """The four component scores, each 0-100."""
    M: float
    B: float
    S: float
    G: float


class Driver(BaseModel):
    """One SHAP driver: which feature, its value, and its impact."""
    feature: str
    value: Optional[Union[int, float, str]] = None
    impact: float


class PredictionOut(BaseModel):
    """Response of /predict-fraud."""
    transaction_id: str
    scores: ComponentScores
    risk_score: float
    risk_level: RiskLevel
    action: str
    top_drivers: List[Driver]
    summary: str


class FeedbackIn(BaseModel):
    """Analyst decision on a flagged transaction."""
    transaction_id: str
    label: Literal["fraud", "genuine"]
    analyst_note: Optional[str] = None


class AlertOut(BaseModel):
    """One row in the alerts table on the dashboard."""
    transaction_id: str
    account_id: str
    receiver_id: str
    amount: float
    risk_score: float
    risk_level: RiskLevel
    action: str
    summary: str
    created_at: str

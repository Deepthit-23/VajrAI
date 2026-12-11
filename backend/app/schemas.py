"""
Pydantic models for API requests and responses.                  Owner: Team Lead

These are the shared contract between the backend, the ML modules and
the frontend. Change them only after the team agrees.
"""

from datetime import datetime, timedelta, timezone
from typing import Annotated, List, Literal, Optional, Union

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

# An ID: surrounding spaces are removed, and it cannot be empty.
NonEmptyId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

# How far in the future a timestamp may be. One day covers every time zone
# difference between the client and the server.
MAX_FUTURE_SKEW = timedelta(days=1)

RiskLevel = Literal["Low", "Medium", "High", "Critical"]

# The 14 merchant categories the model was trained on (models/feature_columns.json).
MerchantCategory = Literal[
    "entertainment", "food_dining", "gas_transport", "grocery_net",
    "grocery_pos", "health_fitness", "home", "kids_pets", "misc_net",
    "misc_pos", "personal_care", "shopping_net", "shopping_pos", "travel",
]


class TransactionIn(BaseModel):
    """
    A raw transaction sent to /predict-fraud.

    The customer and location fields feed the features the model was trained
    on (see models/feature_columns.json). They are optional: when one is
    missing, ml/features.py falls back to a default value.
    """
    transaction_id: NonEmptyId = Field(..., examples=["TXN0001"])
    account_id: NonEmptyId = Field(..., examples=["ACC1001"])
    receiver_id: NonEmptyId = Field(..., examples=["ACC2002"])
    # In US dollars: the model was trained on the Sparkov dataset, which is in USD.
    amount: float = Field(..., gt=0, examples=[125.0])
    timestamp: datetime = Field(..., examples=["2026-10-05T02:15:00"])
    # Required: the model's score depends strongly on the category, and an
    # unknown category gives a combination it never saw in training.
    merchant_category: MerchantCategory = Field(..., examples=["shopping_net"])
    channel: str = Field("online", examples=["online"])

    # Customer details
    customer_age: Optional[int] = Field(None, ge=0, le=120, examples=[34])
    gender: Optional[Literal["M", "F"]] = Field(None, examples=["F"])
    city_pop: Optional[int] = Field(None, ge=0, examples=[150000])

    # Locations, used for the customer-to-merchant distance
    customer_lat: Optional[float] = Field(None, ge=-90, le=90, examples=[17.385])
    customer_long: Optional[float] = Field(None, ge=-180, le=180, examples=[78.4867])
    merchant_lat: Optional[float] = Field(None, ge=-90, le=90, examples=[19.076])
    merchant_long: Optional[float] = Field(None, ge=-180, le=180, examples=[72.8777])

    @field_validator("timestamp")
    @classmethod
    def timestamp_not_in_future(cls, value: datetime) -> datetime:
        """A transaction cannot happen more than a day from now."""
        # Times without a time zone are compared as UTC.
        if value.tzinfo is None:
            as_utc = value.replace(tzinfo=timezone.utc)
        else:
            as_utc = value.astimezone(timezone.utc)
        if as_utc > datetime.now(timezone.utc) + MAX_FUTURE_SKEW:
            raise ValueError("timestamp cannot be in the future")
        return value

    @model_validator(mode="after")
    def receiver_is_not_sender(self) -> "TransactionIn":
        """Paying your own account is not a transfer the model can score."""
        if self.receiver_id == self.account_id:
            raise ValueError("receiver_id must be different from account_id")
        return self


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
    top_drivers: List[Driver] = []
    scores: Optional[ComponentScores] = None
    merchant_category: Optional[str] = None
    timestamp: Optional[str] = None
    customer_age: Optional[int] = None
    # The analyst's latest decision; None while the alert is waiting for review.
    review_label: Optional[Literal["fraud", "genuine"]] = None
    review_note: Optional[str] = None
    reviewed_at: Optional[str] = None


class GraphNode(BaseModel):
    """One account in the transaction network."""
    id: str
    risk: float                 # average risk score of its transactions, 0-100
    is_center: bool             # true only for the requested account


class GraphEdge(BaseModel):
    """Money sent from one account to another (all transactions combined)."""
    source: str
    target: str
    amount: float               # total amount sent
    count: int                  # number of transactions


class GraphOut(BaseModel):
    """Response of /graph/{account_id}."""
    account_id: str
    nodes: List[GraphNode]
    edges: List[GraphEdge]


# --- Lab: scoring without saving (ml/lab.py) --------------------------------

class LabInput(BaseModel):
    """
    One imagined payment. The history values are given directly instead of
    being read from the database, so nothing has to be stored to try an idea.
    """
    amount: float = Field(..., gt=0, le=50000)
    hour: int = Field(..., ge=0, le=23)
    day_of_week: int = Field(2, ge=0, le=6, description="0 = Monday")
    merchant_category: MerchantCategory
    customer_age: int = Field(35, ge=0, le=120)
    gender: Literal["M", "F"] = "F"
    city_pop: int = Field(50000, ge=0)
    distance_km: float = Field(75, ge=0, le=21000)
    usual_spend: float = Field(70, gt=0, description="Average payment over the last 30 days")
    payments_last_hour: int = Field(0, ge=0, le=50, description="Before this one")
    minutes_since_last: float = Field(600, ge=0, le=43200)
    graph_score: float = Field(0, ge=0, le=100, description="G; 0 = unknown receiver")


class AttackPayment(BaseModel):
    """One payment a thief tries on the stolen card."""
    amount: float = Field(..., gt=0, le=50000)
    merchant_category: MerchantCategory
    minutes_after: int = Field(5, ge=1, le=720, description="Minutes after the previous attempt")


class AttackIn(BaseModel):
    """A whole attack so far. The server re-scores it from the start each time."""
    start_hour: int = Field(..., ge=0, le=23)
    payments: List[AttackPayment] = Field(..., min_length=1, max_length=8)

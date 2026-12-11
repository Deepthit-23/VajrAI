"""
GET /api/v1/alerts                                                Owner: Team Lead

Returns recent flagged transactions for the analyst dashboard.
By default "Low" risk transactions are hidden because they are auto-approved.
"""

from typing import List, Optional

from fastapi import APIRouter, Query

from backend.app import database
from backend.app.schemas import AlertOut

router = APIRouter()

ALL_LEVELS = ["Low", "Medium", "High", "Critical"]


@router.get("/alerts", response_model=List[AlertOut])
def list_alerts(
    include_low: bool = Query(False, description="Also return Low risk transactions"),
    limit: int = Query(50, ge=1, le=500),
    reviewed: Optional[bool] = Query(
        None, description="true: only reviewed, false: only waiting for review"
    ),
):
    levels = ALL_LEVELS if include_low else ALL_LEVELS[1:]
    return database.get_alerts(levels, limit, reviewed)

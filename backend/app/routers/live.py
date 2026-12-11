"""
Real payments on the Bitcoin network.                             Owner: Team Lead

GET  /live            payments seen since `after`, with running totals
POST /live/source     "live", or "recording" when there is no internet
GET  /live/check      look up any payment ID or address and check it
GET  /live/examples   confirmed ransom payments from the public list
GET  /live/cases      saved High and Critical payments, with the decision
POST /live/review     save a payment and the analyst's decision
"""

from functools import lru_cache
import json
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from backend.app import database, lookup
from backend.app.live import monitor
from ml import bitcoin

router = APIRouter(prefix="/live")
EXAMPLES = Path(__file__).resolve().parents[3] / "data" / "live" / "examples.json"


class SourceIn(BaseModel):
    source: Literal["live", "recording"]


class ReviewIn(BaseModel):
    txid: str = Field(pattern=r"^[0-9a-f]{64}$")
    label: Optional[Literal["suspicious", "cleared"]] = None
    note: Optional[str] = Field(None, max_length=500)


@lru_cache(maxsize=1)
def _about() -> dict:
    watch = json.loads(bitcoin.WATCHLIST_PATH.read_text(encoding="utf-8"))
    return {
        "baseline": bitcoin.load_baseline()["info"],
        "watchlist": {k: watch[k] for k in ("updated", "sanctioned", "ransomware")},
    }


@router.get("")
def live(after: int = Query(0, ge=0)):
    try:
        about = _about()
    except FileNotFoundError:
        raise HTTPException(503, "Live data is not set up. Run: python -m scripts.build_bitcoin_baseline")
    monitor.start()
    return {**monitor.snapshot(after), **about}


@router.post("/source")
def set_source(body: SourceIn):
    monitor.use(body.source)
    return {"source": body.source}


@router.get("/check")
def check(q: str = Query(min_length=20, max_length=300)):
    try:
        return lookup.check(q)
    except ValueError:
        raise HTTPException(422, "That is not a Bitcoin payment ID or address. A payment ID has 64 characters; an address starts with 1, 3 or bc1.")
    except lookup.NotFound:
        raise HTTPException(404, "The Bitcoin ledger has no such payment or address.")
    except lookup.LedgerDown:
        raise HTTPException(502, "The public ledger did not answer. Wait a moment and try again.")


@router.get("/examples")
def examples():
    return json.loads(EXAMPLES.read_text(encoding="utf-8")) if EXAMPLES.exists() else []


@router.get("/cases")
def cases(limit: int = Query(200, ge=1, le=500)):
    return database.get_live_payments(limit)


@router.post("/review")
def review(body: ReviewIn):
    if not database.live_payment_exists(body.txid):
        # Not flagged by us, but the analyst wants it on file: use our own copy.
        item = next((p for p in list(monitor.payments) if p["txid"] == body.txid), None)
        if item is None:
            try:
                item = lookup.check(body.txid)
            except (lookup.NotFound, lookup.LedgerDown):
                raise HTTPException(404, "This payment could not be found, so it was not saved.")
        database.save_live_payment(item)
    if body.label:
        database.review_live_payment(body.txid, body.label, body.note)
    return {"status": "saved", "txid": body.txid, "label": body.label}

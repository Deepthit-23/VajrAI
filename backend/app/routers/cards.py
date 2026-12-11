"""
GET /api/v1/cards, /cards/{index}                                 Owner: Team Lead

Real card payments (European bank, September 2013) with the true answer.
The file holds the payments; the scores are computed here when requested.
"""

from functools import lru_cache

from fastapi import APIRouter, HTTPException

from ml import real_cards
from ml.bitcoin import ROOT
import json

router = APIRouter(prefix="/cards")


@lru_cache(maxsize=1)
def _scored() -> dict:
    pack = real_cards.load_pack()
    rows = pack["payments"]
    scores = real_cards.score([r["x"] for r in rows])
    points = [
        {"id": i, "time": r["time"], "fraud": r["fraud"], "amount": r["x"][-1], "score": round(float(s), 2)}
        for i, (r, s) in enumerate(zip(rows, scores))
    ]
    return {"summary": pack["summary"], "curve": pack["curve"], "payments": points}


@router.get("")
def cards():
    try:
        return _scored()
    except Exception as error:
        raise HTTPException(503, "The real card model is missing. Run: python -m scripts.train_real_cards") from error


@router.get("/decay")
def decay():
    path = ROOT / "data" / "evidence" / "bitcoin_decay.json"
    if not path.exists():
        raise HTTPException(503, "Run: python -m scripts.measure_bitcoin_decay")
    return json.loads(path.read_text(encoding="utf-8"))


@router.get("/{index}")
def card(index: int):
    rows = real_cards.load_pack()["payments"]
    if not 0 <= index < len(rows):
        raise HTTPException(404, "No such payment")
    return {**_scored()["payments"][index], "drivers": real_cards.drivers(rows[index]["x"])}

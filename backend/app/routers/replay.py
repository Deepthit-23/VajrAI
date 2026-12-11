"""
GET /api/v1/replay, /replay/stream, /replay/duel                  Owner: Team Lead

Real held-out test transactions with their true label. The file holds only
the transactions (made by scripts/build_replay.py); every score returned here
is computed by the models when it is requested. Nothing is saved.
"""

from datetime import datetime
from functools import lru_cache
import json
from pathlib import Path
import random

from fastapi import APIRouter, HTTPException, Query

from ml.explain import get_shap_drivers_batch
from ml.lab import make_features, score_batch

router = APIRouter()

PACK_PATH = Path(__file__).resolve().parents[3] / "data" / "replay" / "replay_pack.json"


@lru_cache(maxsize=1)
def _read_pack() -> dict:
    return json.loads(PACK_PATH.read_text(encoding="utf-8"))


def load_pack() -> dict:
    try:
        return _read_pack()
    except FileNotFoundError:
        raise HTTPException(503, "Replay data is missing. Run: python -m scripts.build_replay")


def _score(items: list) -> list:
    features = []
    for t in items:
        ts = datetime.fromisoformat(t["timestamp"])
        features.append(make_features(
            amount=t["amount"], hour=ts.hour, day_of_week=ts.weekday(),
            merchant_category=t["merchant_category"], customer_age=t["age"],
            gender=t["gender"], city_pop=t["city_pop"], distance_km=t["distance_km"],
            txn_count_1h=t["txn_count_1h"], ratio=t["amount_to_avg_ratio_30d"],
            time_delta_seconds=t["time_delta_seconds"],
        ))
    results = score_batch(features, [t["graph_score"] for t in items])
    drivers = get_shap_drivers_batch(features, top_n=5)
    return [{**t, **r, "top_drivers": d} for t, r, d in zip(items, results, drivers)]


@router.get("/replay")
def replay_info():
    """Everything except the transactions: map dots and full test-set results."""
    pack = load_pack()
    info = {k: v for k, v in pack.items() if k != "stream"}
    return {**info, "stream_size": len(pack["stream"])}


@router.get("/replay/stream")
def replay_stream(offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100)):
    """The next transactions in time order, scored now."""
    return _score(load_pack()["stream"][offset:offset + limit])


@router.get("/replay/duel")
def replay_duel(rounds: int = Query(8, ge=2, le=20)):
    """Random transactions for "You vs VajrAI", about half of them fraud."""
    stream = load_pack()["stream"]
    # Choose each card's side at random, so a player cannot count the frauds.
    frauds = random.sample([t for t in stream if t["is_fraud"]], rounds)
    genuine = random.sample([t for t in stream if not t["is_fraud"]], rounds)
    picked = [frauds[i] if random.random() < 0.5 else genuine[i] for i in range(rounds)]
    return _score(picked)

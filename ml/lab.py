"""
Scoring without saving: what-if questions, the risk terrain, the attack lab
and the test-data replay.                                     Owner: Team Lead

Everything here uses the same trained models, the same S formula and the same
risk rules as /predict-fraud (ml/models.py and ml/risk.py). The only
difference is that the history features are given as input or built from a
made-up history, and nothing is written to the database.
"""

from datetime import datetime, timedelta
import math

import numpy as np
import pandas as pd

from ml.explain import get_shap_drivers_batch
from ml.features import (
    NIGHT_HOURS,
    TRAINING_CATEGORIES,
    history_stats,
    transform_raw_transaction,
)
from ml.models import _extract_common_values, _load_artifacts, _to_100
from ml.risk import compute_risk_score
from ml.train import s_score_from_row


def score_batch(feature_dicts: list, graph_scores: list = None) -> list:
    """
    Score many feature dicts in one model call.

    Gives the same numbers as evaluate_scores() + compute_risk_score() for
    each row (tests/test_lab.py checks this), but hundreds of times faster.
    G cannot be computed here (it needs a receiver's history in the database),
    so it is passed in, or 0 = "a receiver we know nothing about".
    """
    if not feature_dicts:
        return []
    art = _load_artifacts()
    if art["xgb_model"] is None or art["iso_bundle"] is None:
        raise RuntimeError("Trained models are missing. Run: python -m ml.train")

    rows = pd.DataFrame(
        [_build_row_dict(f, art["feature_cols"]) for f in feature_dicts],
        columns=art["feature_cols"],
    )
    m = art["xgb_model"].predict_proba(rows)[:, 1] * 100.0
    iso = art["iso_bundle"]
    anomaly = -iso["model"].score_samples(rows)
    b = np.clip((anomaly - iso["lo"]) / (iso["hi"] - iso["lo"] + 1e-9), 0, 1) * 100.0
    g = graph_scores or [0.0] * len(feature_dicts)

    results = []
    for i, features in enumerate(feature_dicts):
        scores = {
            "M": _to_100(m[i]),
            "B": _to_100(b[i]),
            "S": _to_100(s_score_from_row(_extract_common_values(features))),
            "G": _to_100(g[i]),
        }
        risk = compute_risk_score(scores)
        results.append({
            "scores": scores, "risk_score": risk["R"],
            "risk_level": risk["level"], "action": risk["action"],
        })
    return results


def _build_row_dict(features: dict, cols: list) -> dict:
    """Like ml.models._build_model_row, without making a DataFrame per row."""
    common = _extract_common_values(features)
    category = f"category_{features.get('merchant_category', '')}"
    return {c: common[c] if c in common else int(c == category) for c in cols}


def make_features(
    *, amount, hour, merchant_category, day_of_week=2, customer_age=35, gender="F",
    city_pop=50000, distance_km=75.0, txn_count_1h=1, ratio=1.0, time_delta_seconds=36000.0,
) -> dict:
    """The model features for a payment described directly."""
    return {
        "amt": float(amount), "amount": float(amount),
        "log_amt": round(math.log1p(amount), 6),
        "hour": int(hour), "day_of_week": int(day_of_week),
        "is_night": int(hour in NIGHT_HOURS),
        "age": float(customer_age), "gender": gender,
        "city_pop": float(city_pop), "distance_km": float(distance_km),
        "txn_count_1h": int(txn_count_1h),
        "amount_to_avg_ratio_30d": round(float(ratio), 4),
        "time_delta_seconds": float(time_delta_seconds),
        "merchant_category": merchant_category,
    }


def features_from_input(x: dict) -> dict:
    """Features for a LabInput dict."""
    minutes = x["minutes_since_last"]
    if x["payments_last_hour"] > 0:
        minutes = min(minutes, 60)     # a payment in the last hour was at most 60 min ago
    return make_features(
        amount=x["amount"], hour=x["hour"], merchant_category=x["merchant_category"],
        day_of_week=x["day_of_week"], customer_age=x["customer_age"], gender=x["gender"],
        city_pop=x["city_pop"], distance_km=x["distance_km"],
        txn_count_1h=x["payments_last_hour"] + 1,
        ratio=x["amount"] / max(x["usual_spend"], 1.0),
        time_delta_seconds=minutes * 60.0,
    )


def input_from_transaction(raw: dict, graph_score: float = 0.0) -> dict:
    """
    The LabInput that reproduces a saved transaction's score, rebuilt from the
    same history /predict-fraud used (only payments made before it).
    """
    f = transform_raw_transaction(raw)
    return {
        "amount": f["amt"], "hour": f["hour"], "day_of_week": f["day_of_week"],
        "merchant_category": f["merchant_category"],
        "customer_age": int(f["age"]), "gender": "M" if f["gender"] else "F",
        "city_pop": int(f["city_pop"]), "distance_km": f["distance_km"],
        "usual_spend": f["amt"] / max(f["amount_to_avg_ratio_30d"], 1e-4),
        "payments_last_hour": f["txn_count_1h"] - 1,
        "minutes_since_last": min(f["time_delta_seconds"] / 60.0, 43200.0),
        "graph_score": graph_score,
    }


# --- What-if ----------------------------------------------------------------

HELD = {"High", "Critical"}


def _nearest(values, current):
    """Candidate values, closest to the current one first."""
    return sorted((v for v in values if v != current), key=lambda v: abs(v - current))


def simulate(x: dict) -> dict:
    """
    Score one imagined payment, explain it, and find the smallest single
    change that would flip the decision (held <-> let through).
    """
    features = features_from_input(x)
    result = score_batch([features], [x["graph_score"]])[0]
    result["top_drivers"] = get_shap_drivers_batch([features], top_n=6)[0]
    result["flips"] = find_flips(x, held=result["risk_level"] in HELD)
    return result


def find_flips(x: dict, held: bool) -> list:
    """For each input on its own: the closest value that flips the decision."""
    amount = x["amount"]
    factors = np.concatenate([np.linspace(0.02, 0.98, 49), np.geomspace(1.05, 40, 45)])
    amounts = sorted({float(round(amount * f)) for f in factors if 1 <= round(amount * f) <= 50000})
    hour = x["hour"]
    candidates = {
        "amount": _nearest(amounts, amount),
        "hour": sorted((h for h in range(24) if h != hour),
                       key=lambda h: min((h - hour) % 24, (hour - h) % 24)),
        "merchant_category": [c for c in TRAINING_CATEGORIES if c != x["merchant_category"]],
        "payments_last_hour": _nearest(range(0, 11), x["payments_last_hour"]),
        "usual_spend": _nearest([10, 25, 50, 75, 100, 150, 250, 400, 700, 1000, 2000], x["usual_spend"]),
        "customer_age": _nearest(range(18, 96, 3), x["customer_age"]),
    }
    trials = [(key, v) for key, values in candidates.items() for v in values]
    scored = score_batch(
        [features_from_input({**x, key: v}) for key, v in trials], [x["graph_score"]] * len(trials)
    )

    flips = {}
    for (key, value), r in zip(trials, scored):
        if (r["risk_level"] in HELD) != held:
            flip = {"field": key, "value": value, "risk_score": r["risk_score"],
                    "risk_level": r["risk_level"]}
            if key == "merchant_category":
                flips.setdefault(key, {**flip, "others": 0})
                flips[key]["others"] += 1
            else:
                flips.setdefault(key, flip)
    return list(flips.values())


TERRAIN_AMOUNTS = [round(float(a), 2) for a in np.geomspace(5, 2000, 26)]


def terrain(x: dict) -> dict:
    """Risk for every hour of the day and 26 amounts, everything else fixed."""
    grid = [(h, a) for h in range(24) for a in TERRAIN_AMOUNTS]
    scored = score_batch(
        [features_from_input({**x, "hour": h, "amount": a}) for h, a in grid],
        [x["graph_score"]] * len(grid),
    )
    n = len(TERRAIN_AMOUNTS)
    return {
        "hours": list(range(24)),
        "amounts": TERRAIN_AMOUNTS,
        "risk": [[r["risk_score"] for r in scored[i * n:(i + 1) * n]] for i in range(24)],
        "level": [[r["risk_level"] for r in scored[i * n:(i + 1) * n]] for i in range(24)],
    }


# --- Attack lab -------------------------------------------------------------

# The stolen card in the attack lab (made up): an ordinary month of payments.
VICTIM = {"customer_age": 58, "gender": "F", "city_pop": 42000, "distance_km": 75.0}
VICTIM_PAST = [24, 61, 112, 9, 48, 83, 37, 140, 55, 18, 72, 96, 31, 66, 12, 104, 45, 58, 89, 27]
VICTIM_USUAL_SPEND = round(sum(VICTIM_PAST) / len(VICTIM_PAST), 2)

OUTCOMES = {
    "Low": "paid",          # auto-approved: the thief gets the money
    "Medium": "otp",        # a code goes to the owner's phone, which the thief does not have
    "High": "held",         # waits for an analyst
    "Critical": "frozen",   # the card is dead, the attack is over
}


def run_attack(start_hour: int, payments: list) -> dict:
    """
    Score a series of payments on one stolen card, in order. Each attempt
    becomes part of the card's history, as it does in the live system.
    """
    now = datetime(2026, 11, 4, start_hour, 0)
    past = [(now - timedelta(hours=14 + 33 * i), float(a)) for i, a in enumerate(VICTIM_PAST)]
    batch = []
    for i, p in enumerate(payments):
        if i:
            now += timedelta(minutes=p["minutes_after"])
        history = {
            "recent": [(t.isoformat(), a) for t, a in past if t >= now - timedelta(days=30)],
            "last_timestamp": max(t for t, _ in past).isoformat(),
        }
        stats = history_stats(history, now, p["amount"])
        batch.append(make_features(
            amount=p["amount"], hour=now.hour, day_of_week=now.weekday(),
            merchant_category=p["merchant_category"],
            txn_count_1h=stats["txn_count_1h"], ratio=stats["amount_to_avg_ratio_30d"],
            time_delta_seconds=stats["time_delta_seconds"], **VICTIM,
        ))
        past.append((now, float(p["amount"])))

    drivers = get_shap_drivers_batch(batch, top_n=3)
    steps, stolen, frozen = [], 0.0, False
    clock = datetime(2026, 11, 4, start_hour, 0)
    for i, (p, r) in enumerate(zip(payments, score_batch(batch))):
        if i:
            clock += timedelta(minutes=p["minutes_after"])
        outcome = OUTCOMES[r["risk_level"]]
        if outcome == "paid":
            stolen += p["amount"]
        steps.append({**p, **r, "time": clock.strftime("%H:%M"), "outcome": outcome,
                      "top_drivers": drivers[i]})
        if outcome == "frozen":
            frozen = True
            break
    return {"steps": steps, "stolen": round(stolen, 2), "frozen": frozen,
            "usual_spend": VICTIM_USUAL_SPEND}

"""
Build data/replay/replay_pack.json for the dashboard's live replay, the
"You vs VajrAI" game and the evidence page.                  Owner: Team Lead

Run from the project root (needs data/raw/*.csv and the trained models):
    python -m scripts.build_replay

What goes into the pack, all from the held-out TEST split (fraudTest.csv),
which the models never saw in training:
    - stream:  a random sample of transactions with their true fraud label.
      The sample is random (fixed seed) and is NOT filtered by whether the
      model got them right, so misses and false alarms are in it too.
      Frauds are over-sampled (see stream_fraud_share): at the real rate of
      about 0.4% a short demo would show almost none.
    - dots:    merchant locations on a half-degree grid. The dashboard draws its map
      from these points.
    - summary, by_category, curve: results on ALL test transactions.

Privacy: the dataset is synthetic, but names, streets and card numbers are
left out anyway. Cards get a neutral label such as "Card 0412".

The stream stores features, not scores. The API scores each transaction with
the real models when the dashboard asks for it.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from ml import risk
from ml.graph_engine import m_flag_threshold
from ml.train import build_features, load_raw
from scripts.tune_risk import compute_component_scores, risk_levels

OUT = Path(__file__).resolve().parents[1] / "data" / "replay" / "replay_pack.json"

SEED = 7
N_FRAUD = 150
N_GENUINE = 600
MERCHANT_PREFIX = "fraud_"      # Sparkov puts this before EVERY merchant name


def _in_mainland(df: pd.DataFrame) -> pd.Series:
    """The map shows the 48 mainland states (the dataset also has a few Alaska cards)."""
    return df["long"].between(-126, -66) & df["lat"].between(24, 50)


def _records(rows: pd.DataFrame, g: pd.Series) -> list:
    out = []
    for n, (idx, r) in enumerate(rows.iterrows(), start=1):
        out.append({
            "id": f"T{n:04d}",
            "card": r["card"],
            "timestamp": r["ts"].isoformat(),
            "amount": round(float(r["amt"]), 2),
            "merchant": str(r["merchant"]).removeprefix(MERCHANT_PREFIX),
            "merchant_category": r["category_name"],
            "city": r["city"], "state": r["state"],
            "lat": round(float(r["lat"]), 3), "long": round(float(r["long"]), 3),
            "age": int(r["age"]), "gender": "M" if r["gender"] == 1 else "F",
            "city_pop": int(r["city_pop"]),
            "distance_km": round(float(r["distance_km"]), 2),
            "txn_count_1h": int(r["txn_count_1h"]),
            "amount_to_avg_ratio_30d": round(float(r["amount_to_avg_ratio_30d"]), 4),
            "time_delta_seconds": float(r["time_delta_seconds"]),
            "graph_score": float(g[idx]),
            "is_fraud": bool(r["is_fraud"]),
        })
    return out


def main():
    print("Loading data and building features...")
    raw = load_raw()
    raw["category_name"] = raw["category"]
    df = build_features(raw)
    cards = {c: f"Card {i:04d}" for i, c in enumerate(sorted(df["cc_num"].unique()), start=1)}
    df["card"] = df["cc_num"].map(cards)

    test = df[df["split"] == "test"]
    print(f"Scoring all {len(test)} test transactions...")
    scores = compute_component_scores(df, test.index)
    levels = risk_levels(scores, risk.WEIGHTS, risk.OVERRIDES)
    held = np.isin(levels, ["High", "Critical"])
    fraud = test["is_fraud"].to_numpy() == 1
    amt = test["amt"].to_numpy()

    summary = {
        "transactions": int(len(test)),
        "from": test["ts"].min().date().isoformat(),
        "to": test["ts"].max().date().isoformat(),
        "frauds": int(fraud.sum()),
        "frauds_held": int((fraud & held).sum()),
        "fraud_usd": round(float(amt[fraud].sum()), 2),
        "fraud_usd_held": round(float(amt[fraud & held].sum()), 2),
        "genuine": int((~fraud).sum()),
        "genuine_held": int((~fraud & held).sum()),
        "frauds_by_level": {lv: int((levels[fraud] == lv).sum()) for lv in risk.LEVEL_ORDER},
        "genuine_by_level": {lv: int((levels[~fraud] == lv).sum()) for lv in risk.LEVEL_ORDER},
    }

    cat = test["category_name"].to_numpy()
    by_category = sorted(
        (
            {"category": c, "frauds": int((fraud & (cat == c)).sum()),
             "held": int((fraud & held & (cat == c)).sum())}
            for c in np.unique(cat)
        ),
        key=lambda x: -x["frauds"],
    )

    # What changes if the model's alarm threshold moves (model score M only).
    m = scores["M"].to_numpy()
    curve = [
        {"threshold": t, "frauds": int((fraud & (m >= t)).sum()),
         "fraud_usd": round(float(amt[fraud & (m >= t)].sum()), 2),
         "false_alarms": int((~fraud & (m >= t)).sum())}
        for t in range(1, 100)
    ]

    pool = test[_in_mainland(test)]
    picked = pd.concat([
        pool[pool["is_fraud"] == 1].sample(N_FRAUD, random_state=SEED),
        pool[pool["is_fraud"] == 0].sample(N_GENUINE, random_state=SEED),
    ]).sort_values("ts")

    half = lambda s: (s * 2).round() / 2  # noqa: E731
    dots = pd.DataFrame({"lon": half(pool["merch_long"]), "lat": half(pool["merch_lat"])})
    dots = dots.value_counts().reset_index(name="n")

    pack = {
        "source": "Sparkov synthetic card transactions, held-out test split (fraudTest.csv)",
        "seed": SEED,
        "stream_fraud_share": N_FRAUD / (N_FRAUD + N_GENUINE),
        "real_fraud_share": float(fraud.mean()),
        "model_threshold": round(m_flag_threshold(), 2),
        "summary": summary,
        "by_category": by_category,
        "curve": curve,
        "dots": [[float(a), float(b), int(n)] for a, b, n in dots.itertuples(index=False)],
        "stream": _records(picked, scores["G"]),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(pack, separators=(",", ":")), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print(f"Saved {len(pack['stream'])} transactions and {len(pack['dots'])} map dots to {OUT}")


if __name__ == "__main__":
    main()

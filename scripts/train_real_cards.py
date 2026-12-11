"""
Train and test the fraud model on real card payments.

    python -m scripts.train_real_cards

Needs data/raw/real/creditcard.csv (151 MB), downloaded from
https://storage.googleapis.com/download.tensorflow.org/data/creditcard.csv

The split is by time: learn from the first 60%, choose the alarm line on the
next 20%, and test once on the last 20%.
"""

import json

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, precision_recall_curve
from xgboost import XGBClassifier

from ml.real_cards import FEATURES, MODEL_PATH, PACK_PATH, ROOT

CSV = ROOT / "data" / "raw" / "real" / "creditcard.csv"


def main():
    data = pd.read_csv(CSV)
    rows_in_file = len(data)
    # 1,081 exact copies: they could put the same payment in train and test.
    data = data.drop_duplicates().sort_values("Time", kind="stable").reset_index(drop=True)
    a, b = int(0.6 * len(data)), int(0.8 * len(data))
    train, val, test = data[:a], data[a:b], data[b:].reset_index(drop=True)

    model = XGBClassifier(
        n_estimators=500, max_depth=5, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8,
        min_child_weight=3, eval_metric="aucpr", random_state=42, n_jobs=8,
    ).fit(train[FEATURES], train["Class"])

    val_score = model.predict_proba(val[FEATURES])[:, 1] * 100
    precision, recall, lines = precision_recall_curve(val["Class"], val_score)
    f1 = 2 * precision * recall / np.maximum(precision + recall, 1e-9)
    line = round(float(lines[f1[:-1].argmax()]))

    model.get_booster().save_model(MODEL_PATH)
    test_score = model.predict_proba(test[FEATURES])[:, 1] * 100
    fraud = (test["Class"] == 1).to_numpy()
    amount = test["Amount"].to_numpy()
    curve = []
    for t in range(1, 100):
        held = test_score >= t
        curve.append({
            "threshold": t, "frauds": int((held & fraud).sum()),
            "false_alarms": int((held & ~fraud).sum()),
            "fraud_eur": round(float(amount[held & fraud].sum()), 2),
        })

    # For the chart: every fraud, every genuine payment that scored 1 or more,
    # and a random 1,500 of the rest. The figures above use all of them.
    rest = np.flatnonzero(~fraud & (test_score < 1))
    shown = np.concatenate([
        np.flatnonzero(fraud | (test_score >= 1)),
        np.random.default_rng(7).choice(rest, 1500, replace=False),
    ])
    shown.sort()
    pack = {
        "summary": {
            "rows_in_file": rows_in_file, "unique_payments": len(data), "train": len(train),
            "train_frauds": int(train["Class"].sum()), "test": len(test), "frauds": int(fraud.sum()),
            "genuine": int((~fraud).sum()), "fraud_eur": round(float(amount[fraud].sum()), 2),
            "line": line,
            "pr_auc": round(float(average_precision_score(fraud, test_score)), 3),
            "pr_auc_random": round(float(fraud.mean()), 5),
            "hours_from": round(test["Time"].min() / 3600, 1), "hours_to": round(test["Time"].max() / 3600, 1),
        },
        "curve": curve,
        "payments": [
            {"time": int(r.Time), "fraud": bool(r.Class), "x": [round(float(getattr(r, f)), 5) for f in FEATURES]}
            for r in test.iloc[shown].itertuples()
        ],
    }
    PACK_PATH.parent.mkdir(parents=True, exist_ok=True)
    PACK_PATH.write_text(json.dumps(pack, separators=(",", ":")), encoding="utf-8")
    print(json.dumps(pack["summary"], indent=1), curve[line - 1], len(shown))


if __name__ == "__main__":
    main()

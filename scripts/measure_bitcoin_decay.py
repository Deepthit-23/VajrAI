"""
Does a fraud model trained on labelled Bitcoin payments stay useful?

    python -m scripts.measure_bitcoin_decay

Trains on the first 29 periods of Elliptic++ (real payments, labelled illicit
or licit), then measures each later period on its own. Answer: it works for
13 more periods (about two weeks each) and then misses almost everything, so
the live page does not use it.

Needs txs_features.csv and txs_classes.csv in data/raw/real, from
https://github.com/git-disl/EllipticPlusPlus
"""

import json

import pandas as pd
from sklearn.metrics import average_precision_score, f1_score
from xgboost import XGBClassifier

from ml.bitcoin import ROOT

RAW = ROOT / "data" / "raw" / "real"
OUT = ROOT / "data" / "evidence" / "bitcoin_decay.json"


def main():
    data = pd.read_csv(RAW / "txs_features.csv").merge(pd.read_csv(RAW / "txs_classes.csv"), on="txId")
    data = data[data["class"] < 3].dropna().copy()
    X = data.drop(columns=["txId", "Time step", "class"])
    y, step = (data["class"] == 1).astype(int), data["Time step"]
    train = step <= 29
    model = XGBClassifier(
        n_estimators=400, max_depth=6, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8,
        eval_metric="aucpr", random_state=42, n_jobs=8,
    ).fit(X[train], y[train])
    periods = []
    for s in range(30, 50):
        here = step == s
        p = model.predict_proba(X[here])[:, 1]
        held = p >= 0.5
        periods.append({
            "period": s, "illicit": int(y[here].sum()), "payments": int(here.sum()),
            "caught": int((held & (y[here] == 1)).sum()), "held": int(held.sum()),
            "pr_auc": round(float(average_precision_score(y[here], p)), 3),
            "f1": round(float(f1_score(y[here], held, zero_division=0)), 3),
        })
    out = {"train_payments": int(train.sum()), "train_illicit": int(y[train].sum()), "periods": periods}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    for p in periods:
        print(p)


if __name__ == "__main__":
    main()

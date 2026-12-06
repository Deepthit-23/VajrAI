"""
Training entry point — Member 2 (ML models).            Owners: Member 1 + Member 2

Run from the project root (VajrAI folder):
    .\\.venv\\Scripts\\python.exe -m ml.train

What it does (simple):
- Load Sparkov CSVs (fraudTrain.csv is OLDER, fraudTest.csv is NEWER — time split).
- Build features (hour, is_night, age, distance, rolling 1h/30d, category dummies).
- Split train chronologically: 85% train / 15% validation (validation = newest 15% of train).
- SMOTE only on train (never validation/test, or you leak).
- Train XGBoost (M) + Isolation Forest (B) + save graph lookup (G) + S is formula.
- Save models to models/ and metrics JSON for Admin Model Monitoring page.

Extra labels: scripts/retrain.py calls train(extra_labels=df) with analyst feedback.
"""

import json
from pathlib import Path

import joblib
import networkx as nx
import numpy as np
import pandas as pd
from imblearn.over_sampling import SMOTE
from sklearn.ensemble import IsolationForest
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
)
from xgboost import XGBClassifier

# ---------------------------------------------------------------------------
# Paths — works whether you run from D:\Mini or D:\Mini\VajrAI
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]
DATA_TRAIN = ROOT / "data" / "raw" / "fraudTrain.csv"
DATA_TEST = ROOT / "data" / "raw" / "fraudTest.csv"
MODELS_DIR = ROOT / "models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Feature engineering (temporary dev_features — until Member 1 finishes ml/features.py)
# ---------------------------------------------------------------------------
BASE = [
    "amt",
    "log_amt",
    "hour",
    "day_of_week",
    "is_night",
    "age",
    "gender",
    "city_pop",
    "distance_km",
    "txn_count_1h",
    "amount_to_avg_ratio_30d",
    "time_delta_seconds",
]


def haversine(lat1, lon1, lat2, lon2):
    """Distance in km between two lat/lon points. jargon: haversine = globe distance formula."""
    lat1, lon1, lat2, lon2 = map(np.radians, [lat1, lon1, lat2, lon2])
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(a))


def load_raw():
    """Load both CSVs and tag split. index_col=0 because Sparkov has an index column."""
    tr = pd.read_csv(DATA_TRAIN, index_col=0)
    tr["split"] = "train"
    te = pd.read_csv(DATA_TEST, index_col=0)
    te["split"] = "test"
    # concat so rolling history is continuous across train->test boundary
    return pd.concat([tr, te], ignore_index=True)


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add all engineered columns. Simple = we add useful numbers the model can learn from."""
    df = df.copy()
    df["ts"] = pd.to_datetime(df["trans_date_trans_time"])
    # sort by card then time so rolling windows are chronological per card
    df = df.sort_values(["cc_num", "ts"]).reset_index(drop=True)

    df["hour"] = df["ts"].dt.hour
    df["day_of_week"] = df["ts"].dt.dayofweek
    df["is_night"] = df["hour"].isin([22, 23, 0, 1, 2, 3]).astype(int)
    df["age"] = (df["ts"] - pd.to_datetime(df["dob"])).dt.days // 365
    df["gender"] = (df["gender"] == "M").astype(int)
    df["log_amt"] = np.log1p(df["amt"])
    df["distance_km"] = haversine(df["lat"], df["long"], df["merch_lat"], df["merch_long"])

    # rolling per card — jargon: rolling = look back in time
    s = df.set_index("ts").groupby("cc_num")["amt"]
    df["txn_count_1h"] = s.rolling("1h").count().values
    cnt30 = s.rolling("30d").count().values
    sum30 = s.rolling("30d").sum().values
    # average without current txn (so model can't peek)
    prev_avg = np.where(cnt30 > 1, (sum30 - df["amt"].values) / np.maximum(cnt30 - 1, 1), df["amt"].values)
    df["amount_to_avg_ratio_30d"] = df["amt"] / np.maximum(prev_avg, 1)
    df["time_delta_seconds"] = df.groupby("cc_num")["unix_time"].diff().fillna(30 * 86400)

    # one-hot categories — turns "grocery_pos" into column category_grocery_pos = 0/1
    return pd.get_dummies(df, columns=["category"], dtype=int)


def feature_cols(df: pd.DataFrame):
    """Ordered list of columns the model actually sees. Never cc_num/trans_num/names."""
    cats = [c for c in df.columns if c.startswith("category_")]
    return BASE + cats


def s_score_from_row(row):
    """Sequence/velocity score S (0-100) — formula, no training. Tuned caps: 8, 600s, 10x."""
    burst = min(max(row.get("txn_count_1h", 1) - 1, 0) / 7, 1)  # 8+ txns/hour = max
    gap = 1 - min(row.get("time_delta_seconds", 1e9) / 600, 1)  # <10 min apart = suspicious
    jump = min(row.get("amount_to_avg_ratio_30d", 1) / 10, 1)  # 10x usual = max
    return 100 * (0.4 * burst + 0.3 * gap + 0.3 * jump)


# ---------------------------------------------------------------------------
# Main training — called by `python -m ml.train` and by scripts/retrain.py
# ---------------------------------------------------------------------------
def train(extra_labels: pd.DataFrame | None = None):
    """
    Train all Member-2 artefacts. extra_labels = feedback DataFrame from analysts
    (must have same raw columns + is_fraud). If None, trains on Sparkov only.
    """
    print("Loading raw CSVs...")
    df = build_features(load_raw())
    FEATS = feature_cols(df)
    print(f"Features: {len(FEATS)} cols -> {FEATS[:6]} ...")

    # ---- handle analyst feedback (retraining) ----
    df["is_feedback"] = False
    if extra_labels is not None and len(extra_labels) > 0:
        print(f"Merging {len(extra_labels)} feedback rows...")
        # extra_labels is raw-like; build features for it the same way
        extra_labels = extra_labels.copy()
        # minimal guard: needs cc_num etc; if missing, skip merging
        if "cc_num" in extra_labels.columns and "is_fraud" in extra_labels.columns:
            fb = build_features(extra_labels)
            # keep only cols that exist in main df, fill missing FEATS with 0
            for c in FEATS:
                if c not in fb.columns:
                    fb[c] = 0
            fb["is_feedback"] = True
            df = pd.concat([df, fb], ignore_index=True)
            print(f"New total rows after feedback: {len(df)}")
        else:
            print("Feedback missing cc_num/is_fraud — skipping merge (expected raw transaction + label).")

    # Feedback rows are newer than every Sparkov row, so a time-based split
    # would put them all in validation. Keep them out of the split and always
    # add them to the training set instead.
    feedback_rows = df[df["is_feedback"]]
    base = df[~df["is_feedback"]]
    train_all = base[base["split"] == "train"].sort_values("ts")
    test = base[base["split"] == "test"].sort_values("ts")
    cut = int(len(train_all) * 0.85)
    train_df, val_df = train_all.iloc[:cut], train_all.iloc[cut:]
    if len(feedback_rows) > 0:
        train_df = pd.concat([train_df, feedback_rows], ignore_index=True)
        print(f"Added {len(feedback_rows)} feedback rows to the training set")
    print(f"Split -> train {len(train_df)} | val {len(val_df)} | test {len(test)} (time-based, no shuffle)")
    print(f"Fraud % train {train_df['is_fraud'].mean()*100:.3f} | val {val_df['is_fraud'].mean()*100:.3f} | test {test['is_fraud'].mean()*100:.3f}")

    X_train, y_train = train_df[FEATS], train_df["is_fraud"]
    X_val, y_val = val_df[FEATS], val_df["is_fraud"]
    X_test, y_test = test[FEATS], test["is_fraud"]

    # ---------------- XGBoost M ----------------
    print("\n[1/3] Training XGBoost (M) with SMOTE on train only...")
    sm = SMOTE(sampling_strategy=0.10, random_state=42)
    X_res, y_res = sm.fit_resample(X_train, y_train)
    print(f"  SMOTE {len(X_train)} -> {len(X_res)} (fraud {y_res.mean()*100:.2f}%)")

    # xgboost 3.x uses early stopping via callbacks; keep params simple for report
    model = XGBClassifier(
        n_estimators=500,
        max_depth=6,
        learning_rate=0.1,
        subsample=0.8,
        colsample_bytree=0.8,
        eval_metric="aucpr",
        n_jobs=-1,
        random_state=42,
        verbosity=1,
    )
    # try new API first, fall back to old if needed
    try:
        model.fit(X_res, y_res, eval_set=[(X_val, y_val)], verbose=50)
    except TypeError:
        model.fit(X_res, y_res, eval_set=[(X_val, y_val)], verbose=True)

    pv = model.predict_proba(X_val)[:, 1]
    p, r, t = precision_recall_curve(y_val, pv)
    # best F1 on validation (never test!)
    f1s = 2 * p * r / (p + r + 1e-9)
    best_t = float(t[np.argmax(f1s[:-1])]) if len(t) > 0 else 0.5
    print(f"  Best threshold on val (max F1): {best_t:.4f}")

    pt = model.predict_proba(X_test)[:, 1]
    pred = (pt >= best_t).astype(int)
    pr_auc = float(average_precision_score(y_test, pt))
    prec = float(precision_score(y_test, pred, zero_division=0))
    rec = float(recall_score(y_test, pred, zero_division=0))
    f1 = float(f1_score(y_test, pred, zero_division=0))
    cm = confusion_matrix(y_test, pred).tolist()
    print(f"  TEST PR-AUC {pr_auc:.4f} | P {prec:.4f} R {rec:.4f} F1 {f1:.4f} | thr {best_t:.4f}")
    print(f"  Confusion [[TN,FP],[FN,TP]] = {cm}")

    model.save_model(str(MODELS_DIR / "xgboost_model.json"))
    json.dump(FEATS, open(MODELS_DIR / "feature_columns.json", "w"), indent=2)
    metrics_xgb = {
        "pr_auc": pr_auc,
        "precision": prec,
        "recall": rec,
        "f1": f1,
        "threshold": best_t,
        "confusion_matrix": cm,
    }
    json.dump({"xgboost": metrics_xgb}, open(MODELS_DIR / "metrics_xgb.json", "w"), indent=2)
    print("  Saved xgboost_model.json + feature_columns.json + metrics_xgb.json")

    # ---------------- Isolation Forest B ----------------
    print("\n[2/3] Training Isolation Forest (B) on NORMAL only...")
    normal = train_df[train_df["is_fraud"] == 0]
    iso = IsolationForest(n_estimators=200, max_samples=256, contamination="auto", n_jobs=-1, random_state=42)
    iso.fit(normal[FEATS])
    raw_train = -iso.score_samples(train_df[FEATS])  # higher = weirder
    lo, hi = np.percentile(raw_train, [1, 99.9])

    def to_0_100(raw):
        return np.clip((raw - lo) / (hi - lo + 1e-9), 0, 1) * 100

    b_test = to_0_100(-iso.score_samples(X_test))
    b_pr = float(average_precision_score(y_test, b_test))
    print(f"  B PR-AUC {b_pr:.4f} (expected lower than XGB — that's normal, it catches new patterns)")
    print(f"  B scale lo {lo:.4f} hi {hi:.4f}")
    joblib.dump({"model": iso, "lo": float(lo), "hi": float(hi)}, MODELS_DIR / "iso_forest.pkl")
    print("  Saved iso_forest.pkl")

    # ---------------- Graph G (lookup) ----------------
    print("\n[3/3] Building graph lookup (G) — simulated device_id (limitation: Sparkov has no device/IP)...")
    # use raw df before feature building for cc_num uniqueness
    raw_all = load_raw()
    rng = np.random.default_rng(42)
    cards = raw_all["cc_num"].unique()
    device = {c: f"DEV-{i}" for i, c in enumerate(cards)}  # each card its own device
    # ~5% innocent sharing (family/shared device)
    share = rng.choice(cards, size=int(len(cards) * 0.05), replace=False)
    for c in share:
        device[c] = device[rng.choice(cards)]
    # planted fraud rings (DEMO ONLY — for viva explain it's synthetic)
    fraud_cards = raw_all[raw_all["is_fraud"] == 1]["cc_num"].unique()
    rng.shuffle(fraud_cards)
    for i in range(0, min(len(fraud_cards), 60), 6):
        ring = fraud_cards[i : i + 6]
        ring_id = f"RING-{i//6}"
        for c in ring:
            device[c] = ring_id

    G = nx.Graph()
    for c, d in device.items():
        G.add_edge(f"card:{c}", f"dev:{d}")
    dev_cards = {}
    comp_cards = {}
    for comp in nx.connected_components(G):
        n = sum(1 for x in comp if x.startswith("card:"))
        for x in comp:
            if x.startswith("card:"):
                # x is "card:1234" -> extract cc
                try:
                    comp_cards[int(x[5:])] = n
                except ValueError:
                    comp_cards[x[5:]] = n
    for d in set(device.values()):
        dev_cards[d] = G.degree(f"dev:{d}")

    joblib.dump({"device": device, "dev_cards": dev_cards, "comp_cards": comp_cards}, MODELS_DIR / "graph_lookup.pkl")
    print(f"  Graph cards {len(cards)} devices {len(set(device.values()))} components {nx.number_connected_components(G)}")
    print("  Saved graph_lookup.pkl")

    # ---------------- S quick check + combined metrics ----------------
    s_test = test.apply(
        lambda r: s_score_from_row(
            {"txn_count_1h": r["txn_count_1h"], "time_delta_seconds": r["time_delta_seconds"], "amount_to_avg_ratio_30d": r["amount_to_avg_ratio_30d"]}
        ),
        axis=1,
    )
    s_pr = float(average_precision_score(y_test, s_test))
    # G score for test
    lk = {"device": device, "dev_cards": dev_cards, "comp_cards": comp_cards}

    def g_score(cc):
        d = lk["device"].get(cc)
        if d is None:
            return 0.0
        return 100 * (0.6 * min((lk["dev_cards"][d] - 1) / 5, 1) + 0.4 * min((lk["comp_cards"].get(cc, 1) - 1) / 9, 1))

    g_test = test["cc_num"].apply(g_score)
    g_pr = float(average_precision_score(y_test, g_test))
    print(f"\n  S PR-AUC {s_pr:.4f} | G PR-AUC {g_pr:.4f}")

    all_metrics = {
        "xgboost": metrics_xgb,
        "isolation_forest": {"pr_auc": b_pr, "lo": float(lo), "hi": float(hi)},
        "sequence": {"pr_auc": s_pr},
        "graph": {"pr_auc": g_pr},
        "note": "Sparkov is synthetic — very high XGBoost scores are expected; Isolation Forest is intentionally weaker (unsupervised). Graph uses simulated device_id as Sparkov has no device/IP (report limitation).",
    }
    json.dump(all_metrics, open(MODELS_DIR / "metrics.json", "w"), indent=2)
    print("\nSaved models/metrics.json for Admin Model Monitoring page")
    print("Done! Next: ml/graph_engine.py and ml/models.py will load these files with fallback to mock if missing.")


def main():
    train(extra_labels=None)


if __name__ == "__main__":
    main()

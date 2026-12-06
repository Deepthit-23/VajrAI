"""
Choose the risk-score weights and override rules on the VALIDATION split,
then report the chosen option once on the TEST split.        Owner: Team Lead

Run from the project root (needs data/raw/fraudTrain.csv and fraudTest.csv
and the trained models in models/):
    python -m scripts.tune_risk

Why validation: the test split must stay unseen until the very end. If we
picked weights by looking at test results, the reported numbers would be too
optimistic. The validation split is the same one ml/train.py uses: the last
15% (by time) of the training CSV.

Output:
    - a comparison table on validation
    - the chosen option and its test-set result
    - models/metrics.json["risk_bands"] with both results (for the report)
"""

import json
from collections import defaultdict, deque
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score
from xgboost import XGBClassifier

from ml import risk
from ml.graph_engine import (
    FAN_IN_WINDOW,
    RISKY_WINDOW,
    graph_score_from_stats,
    m_flag_threshold,
)
from ml.train import build_features, load_raw, s_score_from_row

MODELS_DIR = Path(__file__).resolve().parents[1] / "models"

# Requirements for the chosen option (on validation).
MIN_FRAUD_HIGH_PLUS = 0.85        # at least 85% of frauds reach High or Critical
MAX_GENUINE_HIGH_PLUS = 0.001     # at most 0.1% of genuine reach High or Critical
MAX_GENUINE_CRITICAL = 0.0001     # at most 0.01% of genuine get frozen

LEVELS = np.array(["Low", "Medium", "High", "Critical"])

# Candidate options. "override" = None means plain weighted sum.
_CURRENT = {"M": 0.40, "B": 0.25, "S": 0.20, "G": 0.15}
_REWEIGHTED = {"M": 0.60, "B": 0.20, "S": 0.15, "G": 0.05}
_M_HEAVY = {"M": 0.70, "B": 0.15, "S": 0.10, "G": 0.05}


def _override(critical_m, critical_b, critical_s):
    return {
        "high_if_m_at_least": round(m_flag_threshold(), 2),
        "critical_if": {"m_at_least": critical_m, "b_at_least": critical_b, "s_at_least": critical_s},
    }


CANDIDATES = [
    ("A  original weights", _CURRENT, None),
    ("B  reweighted 0.60/0.20/0.15/0.05", _REWEIGHTED, None),
    ("C  M-heavy 0.70/0.15/0.10/0.05", _M_HEAVY, None),
]
for weights_name, weights in [("original", _CURRENT), ("reweighted", _REWEIGHTED)]:
    for crit in [(90, 80, 40), (95, 90, 50), (98, 95, 60)]:
        CANDIDATES.append(
            (f"{weights_name} + override M>={crit[0]} & (B>={crit[1]} | S>={crit[2]})",
             weights, _override(*crit))
        )


# ---------------------------------------------------------------------------
# Scores for every row
# ---------------------------------------------------------------------------
def compute_component_scores(df: pd.DataFrame, rows: pd.Index) -> pd.DataFrame:
    """M, B, S, G for the given rows, computed exactly like live scoring."""
    feats = json.loads((MODELS_DIR / "feature_columns.json").read_text(encoding="utf-8"))
    xgb = XGBClassifier()
    xgb.load_model(str(MODELS_DIR / "xgboost_model.json"))
    iso = joblib.load(MODELS_DIR / "iso_forest.pkl")

    # M for every row: the graph score needs to know which EARLIER payments
    # were flagged, including payments from before the evaluated period.
    print("  M (XGBoost) for all rows...")
    m_all = pd.Series(xgb.predict_proba(df[feats])[:, 1] * 100.0, index=df.index)

    out = pd.DataFrame(index=rows)
    out["M"] = m_all.loc[rows]

    print("  B (Isolation Forest)...")
    raw = -iso["model"].score_samples(df.loc[rows, feats])
    out["B"] = np.clip((raw - iso["lo"]) / (iso["hi"] - iso["lo"] + 1e-9), 0, 1) * 100.0

    print("  S (velocity)...")
    out["S"] = [
        s_score_from_row({"txn_count_1h": a, "time_delta_seconds": b, "amount_to_avg_ratio_30d": c})
        for a, b, c in df.loc[rows, ["txn_count_1h", "time_delta_seconds", "amount_to_avg_ratio_30d"]].itertuples(index=False)
    ]

    print("  G (receiver network, walking all payments in time order)...")
    out["G"] = _graph_scores(df, m_all, set(rows))
    return out


def _graph_scores(df: pd.DataFrame, m_all: pd.Series, wanted: set) -> pd.Series:
    """Replay every payment in time order and score G like ml/graph_engine.py."""
    threshold = m_flag_threshold()
    history = defaultdict(deque)          # receiver -> deque[(ts, payer, flagged)]
    scores = {}
    order = df.sort_values(["ts", "unix_time"])
    for idx, ts, payer, receiver in zip(order.index, order["ts"], order["cc_num"], order["merchant"]):
        h = history[receiver]
        while h and h[0][0] < ts - RISKY_WINDOW:
            h.popleft()
        if idx in wanted:
            if h:
                payers = {p for t, p, _ in h if t >= ts - FAN_IN_WINDOW}
                payers.add(payer)
                flagged = sum(f for _, _, f in h)
                scores[idx] = graph_score_from_stats(len(payers), flagged, len(h))
            else:
                scores[idx] = 0.0
        h.append((ts, payer, m_all[idx] >= threshold))
    return pd.Series(scores)


# ---------------------------------------------------------------------------
# Risk levels (vectorised copy of ml/risk.py, checked against it below)
# ---------------------------------------------------------------------------
def risk_levels(s: pd.DataFrame, weights: dict, override) -> np.ndarray:
    r = sum(w * np.clip(s[k].to_numpy(), 0, 100) for k, w in weights.items())
    r = np.round(r, 2)
    level = np.select([r <= 30, r <= 60, r <= 85], [0, 1, 2], 3)
    if override:
        m, b, sv = s["M"].to_numpy(), s["B"].to_numpy(), s["S"].to_numpy()
        level = np.where(m >= override["high_if_m_at_least"], np.maximum(level, 2), level)
        c = override["critical_if"]
        crit = (m >= c["m_at_least"]) & ((b >= c["b_at_least"]) | (sv >= c["s_at_least"]))
        level = np.where(crit, 3, level)
    return LEVELS[level]


def summarise(levels: np.ndarray, is_fraud: np.ndarray) -> dict:
    f, g = is_fraud == 1, is_fraud == 0
    high_plus = np.isin(levels, ["High", "Critical"])
    return {
        "fraud_high_plus": float(high_plus[f].mean()),
        "fraud_critical": float((levels[f] == "Critical").mean()),
        "fraud_low": float((levels[f] == "Low").mean()),
        "genuine_high_plus": float(high_plus[g].mean()),
        "genuine_medium_plus": float((levels[g] != "Low").mean()),
        "genuine_critical": float((levels[g] == "Critical").mean()),
    }


def passes(m: dict) -> bool:
    return (m["fraud_high_plus"] >= MIN_FRAUD_HIGH_PLUS
            and m["genuine_high_plus"] <= MAX_GENUINE_HIGH_PLUS
            and m["genuine_critical"] <= MAX_GENUINE_CRITICAL)


def print_row(name: str, m: dict, mark: str = "") -> None:
    print(f"  {name:<52} {m['fraud_high_plus']*100:6.1f} {m['fraud_critical']*100:6.1f} "
          f"{m['fraud_low']*100:6.1f} | {m['genuine_high_plus']*100:6.3f} "
          f"{m['genuine_medium_plus']*100:6.2f} {m['genuine_critical']*100:6.3f} {mark}")


HEADER = ("  {:<52} {:>6} {:>6} {:>6} | {:>6} {:>6} {:>6}\n"
          "  {:<52} {:>6} {:>6} {:>6} | {:>6} {:>6} {:>6}").format(
    "", "fraud%", "fraud%", "fraud%", "genu%", "genu%", "genu%",
    "option", "High+", "Crit", "Low", "High+", "Med+", "Crit")


def main():
    print("Loading data and building features (same as ml/train.py)...")
    df = build_features(load_raw())
    df["ts"] = pd.to_datetime(df["ts"])

    train_all = df[df["split"] == "train"].sort_values("ts")
    cut = int(len(train_all) * 0.85)
    val_rows = train_all.index[cut:]
    test_rows = df.index[df["split"] == "test"]
    print(f"Validation rows: {len(val_rows)} | Test rows: {len(test_rows)}")

    print("Computing component scores...")
    scores = compute_component_scores(df, val_rows.append(test_rows))
    val, test = scores.loc[val_rows], scores.loc[test_rows]
    y_val = df.loc[val_rows, "is_fraud"].to_numpy()
    y_test = df.loc[test_rows, "is_fraud"].to_numpy()

    print("\nHow well each score separates fraud on validation (PR-AUC; random = "
          f"{y_val.mean():.4f}):")
    for k in ["M", "B", "S", "G"]:
        print(f"  {k}: {average_precision_score(y_val, val[k]):.4f}")

    print(f"\nOptions on VALIDATION (goal: fraud High+ >= {MIN_FRAUD_HIGH_PLUS:.0%}, "
          f"genuine High+ <= {MAX_GENUINE_HIGH_PLUS:.1%}, genuine Critical <= {MAX_GENUINE_CRITICAL:.2%})")
    print(HEADER)
    results = []
    for name, weights, override in CANDIDATES:
        m = summarise(risk_levels(val, weights, override), y_val)
        results.append((name, weights, override, m))
        print_row(name, m, "ok" if passes(m) else "")

    ok = [r for r in results if passes(r[3])]
    if not ok:
        print("\nNo option meets every goal; showing the one with the most frauds in High+.")
        ok = results
    # Most frauds frozen, then most frauds reviewed (compared at 0.1% steps, so
    # tiny differences count as ties). Ties: fewer frauds left at Low, then
    # fewer genuine customers bothered (OTP or worse), then fewer sent to review.
    def preference(r):
        m = r[3]
        return (round(m["fraud_critical"], 3), round(m["fraud_high_plus"], 3),
                -round(m["fraud_low"], 3), -round(m["genuine_medium_plus"], 4),
                -m["genuine_high_plus"])

    best = max(ok, key=preference)
    name, weights, override, val_metrics = best
    print(f"\nChosen on validation: {name}")
    print(f"  weights  = {weights}")
    print(f"  override = {override}")

    in_use = (risk.WEIGHTS == weights) and (risk.OVERRIDES == override)
    print(f"  ml/risk.py already uses this option: {'yes' if in_use else 'NO - update ml/risk.py'}")

    if in_use:
        sample = val.sample(min(len(val), 20000), random_state=0)
        expected = risk_levels(sample, weights, override)
        actual = [risk.compute_risk_score(row)["level"] for row in sample.to_dict("records")]
        assert list(expected) == actual, "tune_risk.py and ml/risk.py disagree"
        print("  checked: ml/risk.py gives the same levels as this script on 20,000 rows")

    print("\nChosen option on TEST (reported once, not used for choosing):")
    print(HEADER)
    test_metrics = summarise(risk_levels(test, weights, override), y_test)
    original_test = summarise(risk_levels(test, _CURRENT, None), y_test)
    print_row("original weights (for comparison)", original_test)
    print_row(name, test_metrics)

    metrics_path = MODELS_DIR / "metrics.json"
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    metrics["risk_bands"] = {
        "chosen_option": name,
        "weights": weights,
        "override": override,
        "chosen_on": "validation split (last 15% of fraudTrain.csv by time)",
        "validation": val_metrics,
        "test": test_metrics,
        "test_with_original_weights": original_test,
        "component_pr_auc_validation": {
            k: float(average_precision_score(y_val, val[k])) for k in ["M", "B", "S", "G"]
        },
        "fraud_rate_validation": float(y_val.mean()),
    }
    metrics_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(f"\nSaved to {metrics_path} under 'risk_bands'.")


if __name__ == "__main__":
    main()

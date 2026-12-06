"""
Component model scores M, B, S, G.                               Owner: Member 2

    M = XGBoost fraud probability       (0-100)
    B = Isolation Forest anomaly score  (0-100)
    S = Sequence / velocity score       (0-100)
    G = Graph score from graph_engine   (0-100)
"""

import json
import math
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from xgboost import XGBClassifier

from ml.graph_engine import compute_graph_score
from ml.train import s_score_from_row

_MODELS_DIR = Path(__file__).resolve().parents[1] / "models"
_DEFAULT_TIME_DELTA_SECONDS = 30 * 86400.0


def _to_100(value: float) -> float:
    """Clamp to 0-100 and round to 2 decimals."""
    return float(round(max(0.0, min(100.0, float(value))), 2))


@lru_cache(maxsize=1)
def _load_artifacts() -> dict:
    """Load trained XGBoost, Isolation Forest, and feature columns if present."""
    cols_path = _MODELS_DIR / "feature_columns.json"
    xgb_path = _MODELS_DIR / "xgboost_model.json"
    iso_path = _MODELS_DIR / "iso_forest.pkl"

    feature_cols = None
    if cols_path.exists():
        with open(cols_path, encoding="utf-8") as f:
            feature_cols = json.load(f)

    xgb_model = None
    if xgb_path.exists() and feature_cols:
        xgb_model = XGBClassifier()
        xgb_model.load_model(str(xgb_path))

    iso_bundle = None
    if iso_path.exists() and feature_cols:
        iso_bundle = joblib.load(iso_path)

    return {
        "feature_cols": feature_cols,
        "xgb_model": xgb_model,
        "iso_bundle": iso_bundle,
    }


def _encode_gender(value) -> int:
    """Map gender values to the binary encoding used during training."""
    if isinstance(value, (int, float)):
        return int(value)
    return 1 if str(value).strip().upper() == "M" else 0


def _extract_common_values(feature_dict: dict) -> dict:
    """Normalize stub and Sparkov feature keys into training-time equivalents."""
    amt = float(feature_dict.get("amt", feature_dict.get("amount", 0.0)))
    ratio = float(
        feature_dict.get(
            "amount_to_avg_ratio_30d",
            feature_dict.get("amount_to_avg_ratio", 1.0),
        )
    )
    txn_count_1h = float(
        feature_dict.get("txn_count_1h", feature_dict.get("txn_count_last_1h", 1.0))
    )
    time_delta = float(
        feature_dict.get("time_delta_seconds", _DEFAULT_TIME_DELTA_SECONDS)
    )
    return {
        "amt": amt,
        "log_amt": float(feature_dict.get("log_amt", math.log1p(max(amt, 0.0)))),
        "hour": int(feature_dict.get("hour", 12)),
        "day_of_week": int(feature_dict.get("day_of_week", 0)),
        "is_night": int(feature_dict.get("is_night", 0)),
        "age": float(feature_dict.get("age", 35.0)),
        "gender": _encode_gender(feature_dict.get("gender", 0)),
        "city_pop": float(feature_dict.get("city_pop", 50000.0)),
        "distance_km": float(feature_dict.get("distance_km", 10.0)),
        "txn_count_1h": txn_count_1h,
        "amount_to_avg_ratio_30d": ratio,
        "time_delta_seconds": time_delta,
    }


def _build_model_row(feature_dict: dict, feature_cols: list[str]) -> pd.DataFrame:
    """Build a single-row DataFrame matching models/feature_columns.json."""
    common = _extract_common_values(feature_dict)
    raw_category = str(
        feature_dict.get("category", feature_dict.get("merchant_category", ""))
    ).strip().lower()

    row = {}
    for col in feature_cols:
        if col in common:
            row[col] = common[col]
        elif col.startswith("category_"):
            if col in feature_dict:
                row[col] = int(feature_dict[col])
            else:
                row[col] = int(col == f"category_{raw_category}")
        else:
            row[col] = float(feature_dict.get(col, 0.0))

    return pd.DataFrame([row], columns=feature_cols)


def evaluate_scores(feature_dict: dict) -> dict:
    """
    Run every model on one transaction's features.

    Args:
        feature_dict: output of ml.features.transform_raw_transaction.

    Returns:
        {"M": float, "B": float, "S": float, "G": float}, each 0-100.
    """
    artifacts = _load_artifacts()
    feature_cols = artifacts["feature_cols"]
    xgb_model = artifacts["xgb_model"]
    iso_bundle = artifacts["iso_bundle"]

    common = _extract_common_values(feature_dict)
    row_df = (
        _build_model_row(feature_dict, feature_cols)
        if feature_cols is not None
        else None
    )

    if xgb_model is not None and row_df is not None:
        m_score = float(xgb_model.predict_proba(row_df)[0, 1]) * 100.0
    else:
        m_score = 10 + common["amount_to_avg_ratio_30d"] * 15 + common["is_night"] * 20

    if iso_bundle is not None and row_df is not None:
        raw_anomaly = -float(iso_bundle["model"].score_samples(row_df)[0])
        lo = float(iso_bundle["lo"])
        hi = float(iso_bundle["hi"])
        b_score = float(np.clip((raw_anomaly - lo) / (hi - lo + 1e-9), 0.0, 1.0)) * 100.0
    else:
        b_score = 5 + common["amount_to_avg_ratio_30d"] * 12

    s_score = s_score_from_row(common)

    g_score = compute_graph_score(
        feature_dict.get("account_id", ""),
        feature_dict.get("receiver_id", ""),
        feature_dict.get("timestamp"),
    )

    return {
        "M": _to_100(m_score),
        "B": _to_100(b_score),
        "S": _to_100(s_score),
        "G": _to_100(g_score),
    }

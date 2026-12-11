"""
Fraud model for REAL card payments.

Data: 284,807 payments by European cardholders, two days of September 2013,
492 labelled frauds (Worldline and Universite Libre de Bruxelles). The bank
hid the meaning of 28 columns (V1 to V28) to protect customers, so only the
amount and the time can be read in plain words.

Train with: python -m scripts.train_real_cards
"""

from functools import lru_cache
import json
from pathlib import Path

import numpy as np
import xgboost as xgb

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "models" / "real_cards_xgb.json"
PACK_PATH = ROOT / "data" / "evidence" / "real_cards.json"
FEATURES = [f"V{i}" for i in range(1, 29)] + ["Amount"]


@lru_cache(maxsize=1)
def load_model() -> xgb.Booster:
    booster = xgb.Booster()
    booster.load_model(MODEL_PATH)
    return booster


@lru_cache(maxsize=1)
def load_pack() -> dict:
    return json.loads(PACK_PATH.read_text(encoding="utf-8"))


def _matrix(rows: list) -> xgb.DMatrix:
    return xgb.DMatrix(np.array(rows, dtype=float), feature_names=FEATURES)


def score(rows: list) -> np.ndarray:
    """Fraud probability, 0-100, for rows in FEATURES order."""
    return load_model().predict(_matrix(rows)) * 100


def drivers(row: list, top_n: int = 6) -> list:
    """SHAP values: what pushed this one score up or down."""
    shap = load_model().predict(_matrix([row]), pred_contribs=True)[0][:-1]
    order = np.argsort(-np.abs(shap))[:top_n]
    return [{"feature": FEATURES[i], "value": row[i], "impact": round(float(shap[i]), 3)} for i in order]

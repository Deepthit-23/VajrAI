"""
Retraining with analyst feedback.                                 Owner: Team Lead

Run from the project root (needs data/raw/fraudTrain.csv and fraudTest.csv):
    python -m scripts.retrain

Steps:
    1. Load analyst feedback joined with the original transaction from SQLite.
    2. Convert each transaction to the Sparkov dataset's columns, so that
       build_features() in ml/train.py can process it like a training row.
    3. Back up the current models to models/previous/.
    4. Retrain every model with the feedback rows added (ml/train.py).
"""

import json
import shutil
from datetime import datetime
from pathlib import Path

import pandas as pd

from backend.app.database import get_connection

MODELS_DIR = Path(__file__).resolve().parents[1] / "models"
BACKUP_DIR = MODELS_DIR / "previous"
MODEL_FILES = [
    "xgboost_model.json",
    "iso_forest.pkl",
    "graph_lookup.pkl",
    "feature_columns.json",
    "metrics.json",
    "metrics_xgb.json",
]

# Used when an optional field was not sent with the transaction.
# Same defaults as ml/models.py.
DEFAULT_AGE = 35
DEFAULT_GENDER = "F"
DEFAULT_CITY_POP = 50000
DEFAULT_LAT, DEFAULT_LONG = 0.0, 0.0


def load_feedback() -> pd.DataFrame:
    """
    Return one row per labelled transaction with the original fields.
    If a transaction was labelled more than once, the latest label wins.
    """
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT f.label, p.transaction_json
            FROM feedback f
            JOIN predictions p ON p.transaction_id = f.transaction_id
            ORDER BY f.id
            """
        ).fetchall()

    records = []
    for row in rows:
        record = json.loads(row["transaction_json"])
        record["is_fraud"] = 1 if row["label"] == "fraud" else 0
        records.append(record)

    df = pd.DataFrame(records)
    if df.empty:
        return df
    return df.drop_duplicates(subset="transaction_id", keep="last").reset_index(drop=True)


def _value_or(row: pd.Series, key: str, default):
    """row[key], or default when the field is missing or empty."""
    value = row.get(key)
    return default if value is None or pd.isna(value) else value


def to_training_rows(feedback_df: pd.DataFrame) -> pd.DataFrame:
    """
    Convert API transactions into Sparkov-style rows, the format that
    build_features() in ml/train.py expects.
    """
    rows = []
    for _, row in feedback_df.iterrows():
        ts = pd.to_datetime(row["timestamp"])
        age = int(_value_or(row, "customer_age", DEFAULT_AGE))
        # A missing location falls back to the other one, so a missing value
        # never creates a fake long distance.
        lat = float(_value_or(row, "customer_lat", _value_or(row, "merchant_lat", DEFAULT_LAT)))
        long = float(_value_or(row, "customer_long", _value_or(row, "merchant_long", DEFAULT_LONG)))
        rows.append(
            {
                "cc_num": row["account_id"],
                "amt": float(row["amount"]),
                "trans_date_trans_time": ts.strftime("%Y-%m-%d %H:%M:%S"),
                "unix_time": int(ts.timestamp()),
                "category": _value_or(row, "merchant_category", "other"),
                # build_features() turns dob back into age at transaction time.
                "dob": (ts - pd.DateOffset(years=age)).strftime("%Y-%m-%d"),
                "gender": _value_or(row, "gender", DEFAULT_GENDER),
                "lat": lat,
                "long": long,
                # No merchant location -> same as the customer (distance 0).
                "merch_lat": float(_value_or(row, "merchant_lat", lat)),
                "merch_long": float(_value_or(row, "merchant_long", long)),
                "city_pop": int(_value_or(row, "city_pop", DEFAULT_CITY_POP)),
                "is_fraud": int(row["is_fraud"]),
                "split": "train",
            }
        )
    return pd.DataFrame(rows)


def backup_models() -> Path:
    """Copy the current model files to models/previous/<timestamp>/."""
    target = BACKUP_DIR / datetime.now().strftime("%Y%m%d_%H%M%S")
    target.mkdir(parents=True, exist_ok=True)
    for name in MODEL_FILES:
        source = MODELS_DIR / name
        if source.exists():
            shutil.copy2(source, target / name)
    return target


def main():
    feedback_df = load_feedback()
    print(f"Loaded {len(feedback_df)} labelled transactions.")
    if feedback_df.empty:
        print("No analyst feedback yet, so there is nothing new to learn. Stopping.")
        return

    training_rows = to_training_rows(feedback_df)
    print(
        f"Fraud: {int(training_rows['is_fraud'].sum())} | "
        f"Genuine: {int((training_rows['is_fraud'] == 0).sum())}"
    )

    backup = backup_models()
    print(f"Backed up current models to {backup}")

    # Imported here so the script starts fast and the helpers above can be
    # used (and tested) without loading the training libraries.
    from ml.train import train

    train(extra_labels=training_rows)
    print(f"Retraining finished. To undo, copy the files back from {backup}")


if __name__ == "__main__":
    main()

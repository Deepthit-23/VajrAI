"""
Retraining with analyst feedback (placeholder).            Owners: Member 1 + Member 2

Run from the project root:
    python -m scripts.retrain

Steps:
    1. Load analyst feedback joined with the original transaction from SQLite.
    2. Append the labelled rows to the training dataset.
    3. Retrain the models (ml/train.py).
"""

import json

import pandas as pd

from backend.app.database import get_connection


def load_feedback() -> pd.DataFrame:
    """Return one row per feedback entry with the original transaction fields."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT f.label, p.transaction_json
            FROM feedback f
            JOIN predictions p ON p.transaction_id = f.transaction_id
            """
        ).fetchall()

    records = []
    for row in rows:
        record = json.loads(row["transaction_json"])
        record["is_fraud"] = 1 if row["label"] == "fraud" else 0
        records.append(record)
    return pd.DataFrame(records)


def main():
    feedback_df = load_feedback()
    print(f"Loaded {len(feedback_df)} feedback rows.")

    # TODO (Member 1): append feedback_df to data/processed/ training data
    #                  (drop duplicates by transaction_id).
    # TODO (Member 2): call the training pipeline in ml/train.py and save
    #                  new model versions to models/.
    print("Retraining not implemented yet. See TODOs in scripts/retrain.py.")


if __name__ == "__main__":
    main()

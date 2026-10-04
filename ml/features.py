"""
Feature engineering for a single transaction.                    Owner: Member 1

Turns the raw transaction sent to the API into the feature dictionary
that the ML models expect.
"""

from datetime import datetime

# TODO (Member 1): replace with real per-account averages from the training data.
DEFAULT_AVG_AMOUNT = 2500.0


def transform_raw_transaction(raw_dict: dict) -> dict:
    """
    Convert a raw transaction into model features.

    Args:
        raw_dict: transaction fields (see TransactionIn in backend/app/schemas.py).

    Returns:
        A flat dict of features. The keys below are the agreed contract.
    """
    # TODO (Member 1): STUB - add real features (rolling averages, txn counts
    # per time window, location change, device change, etc.).
    amount = float(raw_dict.get("amount", 0.0))

    timestamp = raw_dict.get("timestamp")
    if isinstance(timestamp, str):
        timestamp = datetime.fromisoformat(timestamp)
    if timestamp is None:
        timestamp = datetime.now()

    hour = timestamp.hour

    return {
        "transaction_id": raw_dict.get("transaction_id", "unknown"),
        "account_id": raw_dict.get("account_id", "unknown"),
        "receiver_id": raw_dict.get("receiver_id", "unknown"),
        "amount": amount,
        "hour": hour,
        "is_night": int(hour < 6 or hour >= 23),
        "amount_to_avg_ratio": round(amount / DEFAULT_AVG_AMOUNT, 3),
        "txn_count_last_1h": 1,          # TODO (Member 1): compute from history
        "merchant_category": raw_dict.get("merchant_category", "other"),
        "channel": raw_dict.get("channel", "online"),
    }

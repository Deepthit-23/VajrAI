"""
Feature engineering for a single transaction.                    Owner: Member 1

Turns the raw transaction sent to the API into the feature dictionary
that the ML models expect, computing live rolling history features from
earlier transactions stored in SQLite.
"""

from datetime import datetime, timedelta, timezone
import json
import math
import sqlite3

from backend.app.database import get_connection

DEFAULT_AGE = 35.0
DEFAULT_CITY_POP = 50000.0
DEFAULT_DISTANCE_KM = 10.0
DEFAULT_TIME_DELTA_SECONDS = 30 * 86400.0
NIGHT_HOURS = frozenset({22, 23, 0, 1, 2, 3})

TRAINING_CATEGORIES = (
    "entertainment",
    "food_dining",
    "gas_transport",
    "grocery_net",
    "grocery_pos",
    "health_fitness",
    "home",
    "kids_pets",
    "misc_net",
    "misc_pos",
    "personal_care",
    "shopping_net",
    "shopping_pos",
    "travel",
)


def _parse_timestamp(value) -> datetime:
    """Parse an ISO timestamp string or datetime into a naive UTC/local datetime."""
    if value is None:
        return datetime.now()
    if isinstance(value, str):
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    elif isinstance(value, datetime):
        dt = value
    else:
        raise TypeError(f"Unsupported timestamp type: {type(value)!r}")

    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _safe_parse_timestamp(value) -> datetime | None:
    """Parse stored timestamps without failing on legacy or malformed rows."""
    if not value:
        return None
    try:
        return _parse_timestamp(value)
    except (TypeError, ValueError):
        return None


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return great-circle distance in kilometres between two lat/lon points."""
    phi1, lam1, phi2, lam2 = map(math.radians, (lat1, lon1, lat2, lon2))
    dphi = phi2 - phi1
    dlam = lam2 - lam1
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
    a = min(1.0, max(0.0, a))
    return 6371.0 * 2.0 * math.asin(math.sqrt(a))


def _compute_distance_km(raw_dict: dict) -> float:
    """Compute customer-to-merchant distance, or return fallback if coords missing."""
    coords = (
        raw_dict.get("customer_lat"),
        raw_dict.get("customer_long"),
        raw_dict.get("merchant_lat"),
        raw_dict.get("merchant_long"),
    )
    if any(c is None for c in coords):
        return DEFAULT_DISTANCE_KM
    return round(haversine_km(*(float(c) for c in coords)), 4)


def _encode_gender(value) -> int:
    """Encode gender ('M'/'F' or numeric) to match training binary representation."""
    if value is None:
        return 0
    if isinstance(value, (int, float)):
        return int(value)
    return 1 if str(value).strip().upper() == "M" else 0


def _cold_start_history() -> dict:
    """Return baseline rolling features when an account has no prior history."""
    return {
        "txn_count_1h": 1,
        "amount_to_avg_ratio_30d": 1.0,
        "time_delta_seconds": DEFAULT_TIME_DELTA_SECONDS,
    }


def _get_account_history_stats(
    account_id: str,
    current_ts: datetime,
    current_amt: float,
    current_txn_id: str | None = None,
) -> dict:
    """Compute live rolling history features from prior predictions in SQLite."""
    if not account_id or account_id == "unknown":
        return _cold_start_history()

    try:
        with get_connection() as conn:
            rows = conn.execute(
                """
                SELECT transaction_id, amount, transaction_json, created_at
                FROM predictions
                WHERE account_id = ?
                """,
                (account_id,),
            ).fetchall()
    except sqlite3.Error:
        return _cold_start_history()

    prior_txns: list[tuple[datetime, float]] = []
    for row in rows:
        if current_txn_id and row["transaction_id"] == current_txn_id:
            continue

        payload = {}
        if row["transaction_json"]:
            try:
                payload = json.loads(row["transaction_json"])
            except (TypeError, json.JSONDecodeError):
                payload = {}

        prior_ts = _safe_parse_timestamp(payload.get("timestamp")) or _safe_parse_timestamp(
            row["created_at"]
        )
        if prior_ts is None or prior_ts > current_ts:
            continue

        raw_amt = row["amount"] if row["amount"] is not None else payload.get("amount", 0.0)
        prior_txns.append((prior_ts, float(raw_amt)))

    if not prior_txns:
        return _cold_start_history()

    cutoff_1h = current_ts - timedelta(hours=1)
    cutoff_30d = current_ts - timedelta(days=30)

    txn_count_1h = sum(1 for ts, _ in prior_txns if ts >= cutoff_1h) + 1
    prior_30d_amts = [amt for ts, amt in prior_txns if ts >= cutoff_30d]
    if prior_30d_amts:
        prev_avg = sum(prior_30d_amts) / len(prior_30d_amts)
        ratio_30d = current_amt / max(prev_avg, 1.0)
    else:
        ratio_30d = 1.0

    latest_prior_ts = max(ts for ts, _ in prior_txns)
    time_delta_seconds = max(0.0, (current_ts - latest_prior_ts).total_seconds())

    return {
        "txn_count_1h": int(txn_count_1h),
        "amount_to_avg_ratio_30d": round(float(ratio_30d), 4),
        "time_delta_seconds": round(float(time_delta_seconds), 2),
    }


def transform_raw_transaction(raw_dict: dict) -> dict:
    """
    Convert a raw transaction into model features.

    Args:
        raw_dict: transaction fields (see TransactionIn in backend/app/schemas.py).

    Returns:
        A flat dict containing both legacy contract keys and the 26 trained
        model features expected by ml/models.py and models/feature_columns.json.
    """
    transaction_id = raw_dict.get("transaction_id", "unknown")
    account_id = raw_dict.get("account_id", "unknown")
    receiver_id = raw_dict.get("receiver_id", "unknown")
    amount = float(raw_dict.get("amount", 0.0))

    timestamp = _parse_timestamp(raw_dict.get("timestamp"))
    hour = timestamp.hour
    day_of_week = timestamp.weekday()
    is_night = int(hour in NIGHT_HOURS)

    age = float(raw_dict["customer_age"]) if raw_dict.get("customer_age") is not None else DEFAULT_AGE
    gender = _encode_gender(raw_dict.get("gender"))
    city_pop = float(raw_dict["city_pop"]) if raw_dict.get("city_pop") is not None else DEFAULT_CITY_POP
    distance_km = _compute_distance_km(raw_dict)

    merchant_category = str(raw_dict.get("merchant_category") or "other").strip().lower()
    channel = str(raw_dict.get("channel") or "online").strip().lower()

    history = _get_account_history_stats(
        account_id=account_id,
        current_ts=timestamp,
        current_amt=amount,
        current_txn_id=transaction_id,
    )

    features = {
        # Contract keys
        "transaction_id": transaction_id,
        "account_id": account_id,
        "receiver_id": receiver_id,
        "amount": amount,
        "hour": hour,
        "is_night": is_night,
        "amount_to_avg_ratio": round(history["amount_to_avg_ratio_30d"], 3),
        "txn_count_last_1h": history["txn_count_1h"],
        "merchant_category": merchant_category,
        "channel": channel,
        # Trained model keys (models/feature_columns.json)
        "amt": amount,
        "log_amt": round(math.log1p(max(amount, 0.0)), 6),
        "day_of_week": day_of_week,
        "age": age,
        "gender": gender,
        "city_pop": city_pop,
        "distance_km": distance_km,
        "txn_count_1h": history["txn_count_1h"],
        "amount_to_avg_ratio_30d": history["amount_to_avg_ratio_30d"],
        "time_delta_seconds": history["time_delta_seconds"],
        "category": merchant_category,
    }

    for category_name in TRAINING_CATEGORIES:
        features[f"category_{category_name}"] = int(merchant_category == category_name)

    return features

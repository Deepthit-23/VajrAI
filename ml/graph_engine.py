"""
Graph risk score G (0-100) from the live transaction network.

Every scored transaction is an edge sender -> receiver in the predictions
table. For a new payment we look at the RECEIVER's recent network, using only
payments made before this one:

    fan_in  = number of different accounts that paid this receiver in the
              last hour, including this sender. Many different payers in a
              short time is a money-mule / collection-account pattern.
    risky   = share of the receiver's payments in the last 30 days that the
              model flagged (M >= its decision threshold), smoothed as
              flagged / (n + 2) so that 1 flagged payment out of 1 is not 100%.

    G = 100 * (0.5 * min((fan_in - 1) / 4, 1) + 0.5 * risky)

    A receiver with no earlier payments gets G = 0.

Limitation (put this in the report): in the Sparkov dataset every receiver is
a merchant and fraud comes from stolen cards, not from particular receivers.
On the validation split these signals are close to random (PR-AUC 0.006 for
fan-in and 0.010 for the risky share, where random is 0.006), so G has a small
weight in ml/risk.py. It is kept because it can catch network patterns that a
live system sees but this dataset does not contain.

History: the first version looked accounts up in models/graph_lookup.pkl, a
*simulated* device graph keyed by Sparkov card numbers. Live account IDs never
matched it (G was always 10) and on the dataset it was no better than random
(test PR-AUC 0.004), so it is no longer used for scoring. ml/train.py still
builds it for the training report.
"""

import json
import sqlite3
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

from backend.app.database import get_receiver_history, to_db_timestamp

_METRICS_PATH = Path(__file__).resolve().parents[1] / "models" / "metrics.json"

FAN_IN_WINDOW = timedelta(hours=1)
RISKY_WINDOW = timedelta(days=30)
FAN_IN_FOR_MAX = 5              # 5+ different payers within the hour = full fan-in score
DEFAULT_M_THRESHOLD = 57.0      # used only if models/metrics.json is missing


@lru_cache(maxsize=1)
def m_flag_threshold() -> float:
    """XGBoost decision threshold (0-100) chosen on validation in ml/train.py."""
    try:
        with open(_METRICS_PATH, encoding="utf-8") as f:
            return float(json.load(f)["xgboost"]["threshold"]) * 100.0
    except (OSError, KeyError, ValueError, TypeError):
        return DEFAULT_M_THRESHOLD


def graph_score_from_stats(fan_in: int, flagged: int, prior_count: int) -> float:
    """
    The G formula. Shared by live scoring (below) and scripts/tune_risk.py,
    so both always use exactly the same calculation.
    """
    fan_part = min(max(fan_in - 1, 0) / (FAN_IN_FOR_MAX - 1), 1.0)
    risky_part = flagged / (prior_count + 2) if prior_count > 0 else 0.0
    score = 100.0 * (0.5 * fan_part + 0.5 * risky_part)
    return float(round(max(0.0, min(100.0, score)), 2))


def _parse(value) -> datetime | None:
    db_value = to_db_timestamp(value)
    return datetime.fromisoformat(db_value) if db_value else None


def compute_graph_score(account_id: str, receiver_id: str, timestamp=None) -> float:
    """
    Return the graph risk score G between 0 and 100 for a payment from
    `account_id` to `receiver_id` at `timestamp` (ISO string or datetime).
    """
    if not receiver_id or receiver_id == "unknown":
        return 0.0
    now = _parse(timestamp) or datetime.now()

    try:
        history = get_receiver_history(
            receiver_id,
            since=to_db_timestamp(now - RISKY_WINDOW),
            until=to_db_timestamp(now),
        )
    except sqlite3.Error:
        return 0.0
    if not history:
        return 0.0

    fan_in_cutoff = to_db_timestamp(now - FAN_IN_WINDOW)
    payers = {row["account_id"] for row in history if row["txn_timestamp"] >= fan_in_cutoff}
    payers.add(account_id)

    threshold = m_flag_threshold()
    flagged = sum(1 for row in history if (row["score_m"] or 0.0) >= threshold)

    return graph_score_from_stats(len(payers), flagged, len(history))

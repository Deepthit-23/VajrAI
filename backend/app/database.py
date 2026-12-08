"""
SQLite storage for predictions and analyst feedback.             Owner: Team Lead

Uses Python's built-in sqlite3 module to keep things simple.
The database file location comes from DATABASE_URL in .env.
"""

import json
import os
import sqlite3
from datetime import datetime, timezone

from dotenv import load_dotenv

load_dotenv()

DEFAULT_DATABASE_URL = "sqlite:///./fraud.db"


def get_db_path() -> str:
    """Turn 'sqlite:///./fraud.db' into './fraud.db'."""
    url = os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)
    return url.replace("sqlite:///", "", 1)


def get_connection() -> sqlite3.Connection:
    """Open a connection that returns rows as dict-like objects."""
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    return conn


def to_db_timestamp(value) -> str | None:
    """
    Turn a transaction timestamp (ISO string or datetime) into the fixed-width
    text stored in predictions.txn_timestamp, e.g. "2026-10-05T02:15:00.000000".

    Time-zone aware values are converted to UTC, the same way ml/features.py
    does. Because the width is fixed, comparing these strings in SQL gives the
    same order as comparing the times. Returns None if it cannot be parsed.
    """
    if value is None:
        return None
    try:
        if isinstance(value, str):
            value = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        if not isinstance(value, datetime):
            return None
    except ValueError:
        return None
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value.isoformat(timespec="microseconds")


def _add_column_if_missing(conn, column: str, sql_type: str) -> bool:
    """Add a column to predictions (for databases made before it existed)."""
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(predictions)")}
    if column in columns:
        return False
    conn.execute(f"ALTER TABLE predictions ADD COLUMN {column} {sql_type}")
    return True


def _backfill_txn_timestamps(conn) -> None:
    """Fill txn_timestamp for rows saved before the column existed."""
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(predictions)")}
    if "transaction_json" not in columns:
        return
    rows = conn.execute(
        "SELECT id, transaction_json FROM predictions WHERE txn_timestamp IS NULL"
    ).fetchall()
    for row in rows:
        try:
            timestamp = json.loads(row["transaction_json"] or "{}").get("timestamp")
        except json.JSONDecodeError:
            continue
        conn.execute(
            "UPDATE predictions SET txn_timestamp = ? WHERE id = ?",
            (to_db_timestamp(timestamp), row["id"]),
        )


class DuplicateTransactionError(Exception):
    """Raised by save_prediction() when the transaction_id is already stored."""


def _make_transaction_ids_unique(conn) -> None:
    """
    Allow each transaction_id only once.

    Databases made before this rule may have the same transaction stored more
    than once (e.g. the Score button pressed twice). Keep the first row of each
    ID, then add the unique index so it cannot happen again.
    """
    conn.execute(
        "DELETE FROM predictions WHERE id NOT IN "
        "(SELECT MIN(id) FROM predictions GROUP BY transaction_id)"
    )
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_predictions_txn "
        "ON predictions(transaction_id)"
    )


def init_db() -> None:
    """Create the tables if they do not exist yet."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS predictions (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                transaction_id   TEXT NOT NULL,
                account_id       TEXT,
                receiver_id      TEXT,
                amount           REAL,
                score_m          REAL,
                score_b          REAL,
                score_s          REAL,
                score_g          REAL,
                risk_score       REAL,
                risk_level       TEXT,
                action           TEXT,
                summary          TEXT,
                transaction_json TEXT,   -- raw input, used later by retraining
                top_drivers_json TEXT,   -- SHAP drivers shown on the dashboard
                txn_timestamp    TEXT,   -- when the transaction happened (see to_db_timestamp)
                created_at       TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        # Databases created before these columns existed: add them.
        _add_column_if_missing(conn, "top_drivers_json", "TEXT")
        if _add_column_if_missing(conn, "txn_timestamp", "TEXT"):
            _backfill_txn_timestamps(conn)

        # Account history (ml/features.py) and receiver history (ml/graph_engine.py)
        # look rows up by account/receiver and time. Without these indexes every
        # prediction would scan the whole table.
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_predictions_account_time "
            "ON predictions(account_id, txn_timestamp)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_predictions_receiver_time "
            "ON predictions(receiver_id, txn_timestamp)"
        )
        _make_transaction_ids_unique(conn)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS feedback (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                transaction_id TEXT NOT NULL,
                label          TEXT NOT NULL CHECK (label IN ('fraud', 'genuine')),
                analyst_note   TEXT,
                created_at     TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_feedback_txn_id "
            "ON feedback(transaction_id, id)"
        )


def save_prediction(
    transaction: dict,
    scores: dict,
    risk: dict,
    summary: str,
    top_drivers: list = None,
) -> None:
    """
    Store one prediction result, including its SHAP drivers.

    Raises DuplicateTransactionError if this transaction_id is already stored.
    """
    try:
        _insert_prediction(transaction, scores, risk, summary, top_drivers)
    except sqlite3.IntegrityError as exc:
        raise DuplicateTransactionError(transaction["transaction_id"]) from exc


def _insert_prediction(transaction, scores, risk, summary, top_drivers) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO predictions (
                transaction_id, account_id, receiver_id, amount,
                score_m, score_b, score_s, score_g,
                risk_score, risk_level, action, summary, transaction_json,
                top_drivers_json, txn_timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                transaction["transaction_id"],
                transaction["account_id"],
                transaction["receiver_id"],
                transaction["amount"],
                scores["M"], scores["B"], scores["S"], scores["G"],
                risk["R"], risk["level"], risk["action"], summary,
                json.dumps(transaction, default=str),
                json.dumps(top_drivers or [], default=str),
                to_db_timestamp(transaction.get("timestamp")),
            ),
        )


def get_alerts(levels: list, limit: int = 50, reviewed: bool | None = None) -> list:
    """
    Return the latest predictions whose risk level is in `levels`.

    Joins the latest feedback row (highest feedback.id) per transaction so each
    alert includes `review_label` ("fraud", "genuine", or None) and `reviewed_at`.
    When `reviewed` is True/False, filter to reviewed or pending alerts only.
    """
    placeholders = ", ".join("?" for _ in levels)
    where_clauses = [f"p.risk_level IN ({placeholders})"]
    if reviewed is True:
        where_clauses.append("f.id IS NOT NULL")
    elif reviewed is False:
        where_clauses.append("f.id IS NULL")
    where_sql = " AND ".join(where_clauses)

    with get_connection() as conn:
        rows = conn.execute(
            f"""
            SELECT p.transaction_id, p.account_id, p.receiver_id, p.amount,
                   p.risk_score, p.risk_level, p.action, p.summary, p.created_at,
                   p.top_drivers_json,
                   f.label AS review_label,
                   f.created_at AS reviewed_at
            FROM predictions p
            LEFT JOIN feedback f
              ON f.id = (
                  SELECT MAX(f2.id)
                  FROM feedback f2
                  WHERE f2.transaction_id = p.transaction_id
              )
            WHERE {where_sql}
            ORDER BY p.id DESC
            LIMIT ?
            """,
            (*levels, limit),
        ).fetchall()

    alerts = []
    for row in rows:
        alert = dict(row)
        # Rows saved before this column existed have NULL here.
        alert["top_drivers"] = json.loads(alert.pop("top_drivers_json") or "[]")
        alerts.append(alert)
    return alerts


def get_transfers() -> list:
    """Return sender, receiver, amount and risk score of every scored transaction."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT account_id, receiver_id, amount, risk_score FROM predictions"
        ).fetchall()
    return [dict(row) for row in rows]


def get_account_history(
    account_id: str,
    since: str,
    until: str,
    exclude_transaction_id: str = None,
) -> dict:
    """
    History of one account for the live features, using the indexed
    txn_timestamp column. `since` and `until` are to_db_timestamp() strings.

    Returns:
        {
          "recent": [(txn_timestamp, amount), ...]   # since <= time <= until
          "last_timestamp": str or None              # latest time <= until, any age
        }
    """
    exclude = exclude_transaction_id or ""
    with get_connection() as conn:
        recent = conn.execute(
            """
            SELECT txn_timestamp, amount FROM predictions
            WHERE account_id = ? AND txn_timestamp >= ? AND txn_timestamp <= ?
              AND transaction_id != ?
            """,
            (account_id, since, until, exclude),
        ).fetchall()
        last = conn.execute(
            """
            SELECT MAX(txn_timestamp) AS last FROM predictions
            WHERE account_id = ? AND txn_timestamp <= ? AND transaction_id != ?
            """,
            (account_id, until, exclude),
        ).fetchone()
    return {
        "recent": [(row["txn_timestamp"], row["amount"]) for row in recent],
        "last_timestamp": last["last"],
    }


def get_receiver_history(receiver_id: str, since: str, until: str) -> list:
    """
    Earlier payments to one receiver, for the graph score (ml/graph_engine.py).
    `since` and `until` are to_db_timestamp() strings (both included).

    Returns: [{"account_id", "txn_timestamp", "score_m"}, ...]
    """
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT account_id, txn_timestamp, score_m FROM predictions
            WHERE receiver_id = ? AND txn_timestamp >= ? AND txn_timestamp <= ?
            """,
            (receiver_id, since, until),
        ).fetchall()
    return [dict(row) for row in rows]


def prediction_exists(transaction_id: str) -> bool:
    """Check whether we have scored this transaction before."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT 1 FROM predictions WHERE transaction_id = ? LIMIT 1",
            (transaction_id,),
        ).fetchone()
    return row is not None


def save_feedback(transaction_id: str, label: str, analyst_note: str = None) -> None:
    """Store an analyst's fraud / genuine decision."""
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO feedback (transaction_id, label, analyst_note) VALUES (?, ?, ?)",
            (transaction_id, label, analyst_note),
        )

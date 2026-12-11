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
        _add_column_if_missing(conn, "transaction_json", "TEXT")
        for score in ("score_m", "score_b", "score_s", "score_g"):
            _add_column_if_missing(conn, score, "REAL")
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
        # Real Bitcoin payments kept for review (backend/app/live.py).
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS live_payments (
                txid         TEXT PRIMARY KEY,
                risk_level   TEXT NOT NULL,
                payment_json TEXT NOT NULL,   -- everything the case file shows
                review_label TEXT CHECK (review_label IN ('suspicious', 'cleared')),
                review_note  TEXT,
                reviewed_at  TEXT,
                created_at   TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        # /alerts looks up the latest decision for every row.
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_feedback_txn ON feedback(transaction_id, id)"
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


def get_alerts(levels: list, limit: int = 50, reviewed: bool = None) -> list:
    """
    Return the latest predictions whose risk level is in `levels`, each with
    the analyst's latest decision (review_label is None if not reviewed yet).
    `reviewed` True / False keeps only reviewed / unreviewed rows.
    """
    placeholders = ", ".join("?" for _ in levels)
    review_filter = {
        None: "", True: "AND f.label IS NOT NULL", False: "AND f.label IS NULL",
    }[reviewed]
    with get_connection() as conn:
        rows = conn.execute(
            f"""
            SELECT p.transaction_id, p.account_id, p.receiver_id, p.amount,
                   p.risk_score, p.risk_level, p.action, p.summary, p.created_at,
                   p.score_m, p.score_b, p.score_s, p.score_g,
                   p.top_drivers_json, p.transaction_json,
                   f.label AS review_label, f.analyst_note AS review_note,
                   f.created_at AS reviewed_at
            FROM predictions p
            LEFT JOIN feedback f ON f.id = (
                SELECT MAX(id) FROM feedback WHERE transaction_id = p.transaction_id
            )
            WHERE p.risk_level IN ({placeholders}) {review_filter}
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
        alert["scores"] = {k: alert.pop(f"score_{k.lower()}") or 0.0 for k in "MBSG"}
        raw = json.loads(alert.pop("transaction_json") or "{}")
        alert["merchant_category"] = raw.get("merchant_category")
        alert["timestamp"] = str(raw["timestamp"]) if raw.get("timestamp") else None
        alert["customer_age"] = raw.get("customer_age")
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


def get_transaction(transaction_id: str) -> dict | None:
    """The raw transaction as it was sent, plus its saved G score."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT transaction_json, score_g FROM predictions WHERE transaction_id = ?",
            (transaction_id,),
        ).fetchone()
    if row is None or not row["transaction_json"]:
        return None
    return {"raw": json.loads(row["transaction_json"]), "graph_score": row["score_g"] or 0.0}


def save_feedback(transaction_id: str, label: str, analyst_note: str = None) -> None:
    """Store an analyst's fraud / genuine decision."""
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO feedback (transaction_id, label, analyst_note) VALUES (?, ?, ?)",
            (transaction_id, label, analyst_note),
        )


# --- real Bitcoin payments -----------------------------------------------------

def save_live_payment(item: dict) -> None:
    """Keep a payment for review. The first copy wins, so decisions stay put."""
    with get_connection() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO live_payments (txid, risk_level, payment_json) VALUES (?, ?, ?)",
            (item["txid"], item["risk_level"], json.dumps(item)),
        )


def live_payment_exists(txid: str) -> bool:
    with get_connection() as conn:
        return conn.execute("SELECT 1 FROM live_payments WHERE txid = ?", (txid,)).fetchone() is not None


def review_live_payment(txid: str, label: str, note: str | None) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE live_payments SET review_label = ?, review_note = ?, reviewed_at = CURRENT_TIMESTAMP "
            "WHERE txid = ?",
            (label, note, txid),
        )


def get_live_payments(limit: int) -> list:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM live_payments ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,)
        ).fetchall()
    return [
        {**json.loads(r["payment_json"]), "review_label": r["review_label"],
         "review_note": r["review_note"], "reviewed_at": r["reviewed_at"], "saved_at": r["created_at"]}
        for r in rows
    ]

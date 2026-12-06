"""
SQLite storage for predictions and analyst feedback.             Owner: Team Lead

Uses Python's built-in sqlite3 module to keep things simple.
The database file location comes from DATABASE_URL in .env.
"""

import json
import os
import sqlite3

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
                created_at       TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        # Databases created before top_drivers_json existed: add the column.
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(predictions)")}
        if "top_drivers_json" not in columns:
            conn.execute("ALTER TABLE predictions ADD COLUMN top_drivers_json TEXT")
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


def save_prediction(
    transaction: dict,
    scores: dict,
    risk: dict,
    summary: str,
    top_drivers: list = None,
) -> None:
    """Store one prediction result, including its SHAP drivers."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO predictions (
                transaction_id, account_id, receiver_id, amount,
                score_m, score_b, score_s, score_g,
                risk_score, risk_level, action, summary, transaction_json,
                top_drivers_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
            ),
        )


def get_alerts(levels: list, limit: int = 50) -> list:
    """Return the latest predictions whose risk level is in `levels`."""
    placeholders = ", ".join("?" for _ in levels)
    with get_connection() as conn:
        rows = conn.execute(
            f"""
            SELECT transaction_id, account_id, receiver_id, amount,
                   risk_score, risk_level, action, summary, created_at,
                   top_drivers_json
            FROM predictions
            WHERE risk_level IN ({placeholders})
            ORDER BY id DESC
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

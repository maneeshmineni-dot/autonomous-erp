import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

from paths import DATA_DIR, ensure_data_directories

DB_PATH = DATA_DIR / "erp.db"
DEFAULT_LEDGER_BALANCE = 10000.0


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    ensure_data_directories()
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_db() -> None:
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS ledger_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                balance REAL NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS pending_pos (
                thread_id TEXT PRIMARY KEY,
                item_name TEXT NOT NULL,
                draft_po_json TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS erp_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                thread_id TEXT NOT NULL,
                item_name TEXT NOT NULL,
                status TEXT NOT NULL,
                po_approved INTEGER NOT NULL,
                total_cost REAL NOT NULL DEFAULT 0,
                recommended_price REAL NOT NULL DEFAULT 0,
                ledger_balance_after REAL NOT NULL,
                draft_po_json TEXT,
                messages_json TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            "INSERT OR IGNORE INTO ledger_state (id, balance, updated_at) VALUES (1, ?, ?)",
            (DEFAULT_LEDGER_BALANCE, now),
        )
        conn.commit()


def get_ledger_balance() -> float:
    with _connect() as conn:
        row = conn.execute("SELECT balance FROM ledger_state WHERE id = 1").fetchone()
        return float(row["balance"]) if row else DEFAULT_LEDGER_BALANCE


def set_ledger_balance(balance: float) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        conn.execute(
            "UPDATE ledger_state SET balance = ?, updated_at = ? WHERE id = 1",
            (round(float(balance), 2), now),
        )
        conn.commit()


def upsert_pending_po(thread_id: str, item_name: str, draft_po: Optional[dict[str, Any]]) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO pending_pos (thread_id, item_name, draft_po_json, created_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(thread_id) DO UPDATE SET
                item_name = excluded.item_name,
                draft_po_json = excluded.draft_po_json,
                created_at = excluded.created_at
            """,
            (thread_id, item_name, json.dumps(draft_po) if draft_po is not None else None, now),
        )
        conn.commit()


def delete_pending_po(thread_id: str) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM pending_pos WHERE thread_id = ?", (thread_id,))
        conn.commit()


def list_pending_pos() -> list[dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT thread_id, item_name, draft_po_json, created_at FROM pending_pos ORDER BY created_at DESC"
        ).fetchall()
        return [
            {
                "thread_id": r["thread_id"],
                "item_name": r["item_name"],
                "draft_po": json.loads(r["draft_po_json"]) if r["draft_po_json"] else None,
                "created_at": r["created_at"],
            }
            for r in rows
        ]


def record_erp_run(
    thread_id: str,
    item_name: str,
    status: str,
    po_approved: bool,
    total_cost: float,
    recommended_price: float,
    ledger_balance_after: float,
    draft_po: Optional[dict[str, Any]],
    messages: list[str],
) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO erp_runs (
                thread_id, item_name, status, po_approved, total_cost,
                recommended_price, ledger_balance_after, draft_po_json,
                messages_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                thread_id,
                item_name,
                status,
                1 if po_approved else 0,
                float(total_cost),
                float(recommended_price),
                round(float(ledger_balance_after), 2),
                json.dumps(draft_po) if draft_po is not None else None,
                json.dumps(messages or []),
                now,
            ),
        )
        conn.commit()


def list_erp_runs(limit: int = 50) -> list[dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM erp_runs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [
            {
                "id": r["id"],
                "thread_id": r["thread_id"],
                "item_name": r["item_name"],
                "status": r["status"],
                "po_approved": bool(r["po_approved"]),
                "total_cost": float(r["total_cost"]),
                "recommended_price": float(r["recommended_price"]),
                "ledger_balance_after": float(r["ledger_balance_after"]),
                "draft_po": json.loads(r["draft_po_json"]) if r["draft_po_json"] else None,
                "messages": json.loads(r["messages_json"]) if r["messages_json"] else [],
                "created_at": r["created_at"],
            }
            for r in rows
        ]

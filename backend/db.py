import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator, Optional

from paths import DATA_DIR, ensure_data_directories

DB_PATH = DATA_DIR / "erp.db"
DEFAULT_LEDGER_BALANCE = 10000.0

_supabase_client: Any = None
_supabase_initialized = False


def _get_supabase_client() -> Any:
    global _supabase_client, _supabase_initialized
    if _supabase_initialized:
        return _supabase_client
    _supabase_initialized = True

    url = (os.getenv("SUPABASE_URL") or "").strip()
    key = (
        os.getenv("SUPABASE_SERVICE_ROLE_KEY")
        or os.getenv("SUPABASE_SECRET_KEY")
        or ""
    ).strip()
    if url and key:
        try:
            from supabase import create_client

            _supabase_client = create_client(url, key)
            print("Database backend: Supabase PostgreSQL connected.")
        except Exception as e:
            print(f"Warning: Could not initialize Supabase client, falling back to SQLite: {e}")
            _supabase_client = None
    return _supabase_client


def get_db_backend() -> str:
    return "supabase" if _get_supabase_client() is not None else "sqlite"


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
    sb = _get_supabase_client()
    if sb is not None:
        try:
            res = sb.table("ledger_state").select("balance").eq("id", 1).execute()
            if not res.data:
                sb.table("ledger_state").insert(
                    {
                        "id": 1,
                        "balance": DEFAULT_LEDGER_BALANCE,
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                    }
                ).execute()
        except Exception as e:
            print(f"Warning: Supabase ledger_state check failed (ensure supabase_schema.sql was run): {e}")
        return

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
    sb = _get_supabase_client()
    if sb is not None:
        res = sb.table("ledger_state").select("balance").eq("id", 1).execute()
        if res.data:
            return float(res.data[0]["balance"])
        return DEFAULT_LEDGER_BALANCE

    with _connect() as conn:
        row = conn.execute("SELECT balance FROM ledger_state WHERE id = 1").fetchone()
        return float(row["balance"]) if row else DEFAULT_LEDGER_BALANCE


def set_ledger_balance(balance: float) -> None:
    now = datetime.now(timezone.utc).isoformat()
    rounded = round(float(balance), 2)
    sb = _get_supabase_client()
    if sb is not None:
        sb.table("ledger_state").upsert(
            {"id": 1, "balance": rounded, "updated_at": now}
        ).execute()
        return

    with _connect() as conn:
        conn.execute(
            "UPDATE ledger_state SET balance = ?, updated_at = ? WHERE id = 1",
            (rounded, now),
        )
        conn.commit()


def upsert_pending_po(thread_id: str, item_name: str, draft_po: Optional[dict[str, Any]]) -> None:
    now = datetime.now(timezone.utc).isoformat()
    sb = _get_supabase_client()
    if sb is not None:
        sb.table("pending_pos").upsert(
            {
                "thread_id": thread_id,
                "item_name": item_name,
                "draft_po_json": draft_po,
                "created_at": now,
            }
        ).execute()
        return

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
    sb = _get_supabase_client()
    if sb is not None:
        sb.table("pending_pos").delete().eq("thread_id", thread_id).execute()
        return

    with _connect() as conn:
        conn.execute("DELETE FROM pending_pos WHERE thread_id = ?", (thread_id,))
        conn.commit()


def list_pending_pos() -> list[dict[str, Any]]:
    sb = _get_supabase_client()
    if sb is not None:
        res = sb.table("pending_pos").select("*").order("created_at", desc=True).execute()
        return [
            {
                "thread_id": r["thread_id"],
                "item_name": r["item_name"],
                "draft_po": r.get("draft_po_json"),
                "created_at": r.get("created_at"),
            }
            for r in (res.data or [])
        ]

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
    sb = _get_supabase_client()
    if sb is not None:
        sb.table("erp_runs").insert(
            {
                "thread_id": thread_id,
                "item_name": item_name,
                "status": status,
                "po_approved": bool(po_approved),
                "total_cost": float(total_cost),
                "recommended_price": float(recommended_price),
                "ledger_balance_after": round(float(ledger_balance_after), 2),
                "draft_po_json": draft_po,
                "messages_json": messages or [],
                "created_at": now,
            }
        ).execute()
        return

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
    sb = _get_supabase_client()
    if sb is not None:
        res = sb.table("erp_runs").select("*").order("id", desc=True).limit(limit).execute()
        return [
            {
                "id": r["id"],
                "thread_id": r["thread_id"],
                "item_name": r["item_name"],
                "status": r["status"],
                "po_approved": bool(r.get("po_approved")),
                "total_cost": float(r.get("total_cost", 0.0)),
                "recommended_price": float(r.get("recommended_price", 0.0)),
                "ledger_balance_after": float(r.get("ledger_balance_after", DEFAULT_LEDGER_BALANCE)),
                "draft_po": r.get("draft_po_json"),
                "messages": r.get("messages_json") or [],
                "created_at": r.get("created_at"),
            }
            for r in (res.data or [])
        ]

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

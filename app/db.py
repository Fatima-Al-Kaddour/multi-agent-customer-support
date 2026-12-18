import json
import sqlite3
from pathlib import Path
from typing import Any, Optional

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "support.db"


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS customers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                plan_name TEXT NOT NULL DEFAULT 'Basic',
                status TEXT NOT NULL DEFAULT 'active'
            );

            CREATE TABLE IF NOT EXISTS tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_email TEXT NOT NULL,
                subject TEXT NOT NULL,
                priority TEXT NOT NULL DEFAULT 'medium',
                status TEXT NOT NULL DEFAULT 'open',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS pending_approvals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                customer_email TEXT NOT NULL,
                action_name TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS policies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                content TEXT NOT NULL
            );
            """
        )

        conn.execute(
            """
            INSERT OR IGNORE INTO customers (name, email, plan_name, status)
            VALUES (?, ?, ?, ?)
            """,
            ("Sara Hassan", "sara@example.com", "Starter", "active"),
        )

        existing_policies = conn.execute("SELECT COUNT(*) AS cnt FROM policies").fetchone()["cnt"]
        if existing_policies == 0:
            conn.executemany(
                "INSERT INTO policies (title, category, content) VALUES (?, ?, ?)",
                [
                    (
                        "Refund & Cancellation Policy",
                        "billing",
                        "Subscriptions can be cancelled anytime. Refunds are available within 14 days of initial payment if usage is below 10%.",
                    ),
                    (
                        "Plan Upgrade & Downgrade Rules",
                        "plans",
                        "Upgrades take effect immediately with prorated billing. Downgrades apply at the start of the next billing cycle.",
                    ),
                    (
                        "Technical Support SLA",
                        "support",
                        "Standard tickets receive a response within 24 business hours; high-priority outages are addressed within 2 hours.",
                    ),
                ],
            )
        conn.commit()


def create_ticket(customer_email: str, subject: str, priority: str = "medium") -> dict[str, Any]:
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO tickets (customer_email, subject, priority) VALUES (?, ?, ?)",
            (customer_email, subject, priority),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM tickets WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)


def update_customer_plan(customer_email: str, new_plan: str) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        conn.execute(
            "UPDATE customers SET plan_name = ? WHERE email = ?",
            (new_plan, customer_email),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM customers WHERE email = ?", (customer_email,)).fetchone()
        return dict(row) if row else None


def create_pending_approval(
    session_id: str, customer_email: str, action_name: str, payload: dict[str, Any]
) -> dict[str, Any]:
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO pending_approvals (session_id, customer_email, action_name, payload_json)
            VALUES (?, ?, ?, ?)
            """,
            (session_id, customer_email, action_name, json.dumps(payload)),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM pending_approvals WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)


def get_pending_approval(approval_id: int) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM pending_approvals WHERE id = ?", (approval_id,)).fetchone()
        return dict(row) if row else None


def set_approval_status(approval_id: int, status: str) -> None:
    with get_connection() as conn:
        conn.execute("UPDATE pending_approvals SET status = ? WHERE id = ?", (status, approval_id))
        conn.commit()


def log_message(session_id: str, role: str, content: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO messages (session_id, role, content) VALUES (?, ?, ?)",
            (session_id, role, content),
        )
        conn.commit()


def search_policies(query: str) -> list[dict[str, Any]]:
    keywords = [w.strip().lower() for w in query.split() if len(w.strip()) > 2]
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM policies").fetchall()

    if not keywords:
        return [dict(r) for r in rows]

    scored: list[tuple[int, dict[str, Any]]] = []
    for r in rows:
        text = f"{r['title']} {r['category']} {r['content']}".lower()
        score = sum(1 for kw in keywords if kw in text)
        if score > 0:
            scored.append((score, dict(r)))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in scored] if scored else [dict(r) for r in rows]
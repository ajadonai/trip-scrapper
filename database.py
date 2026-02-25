"""
Trip Scrapper v3.0 — Database Module
SQLite: search history, saved searches, usage stats, scheduled runs, user plans
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Optional

DB_PATH = Path("data/mapleads.db")

# --- Plan Limits ---
PLANS = {
    "free": {
        "name": "Free",
        "daily_searches": 3,
        "max_leads_per_search": 30,
        "exports_per_day": 5,
        "schedules": 0,
        "google_sheets": True,
    },
    "pro": {
        "name": "Pro",
        "daily_searches": 50,
        "max_leads_per_search": 100,
        "exports_per_day": 999,
        "schedules": 10,
        "google_sheets": True,
    },
    "unlimited": {
        "name": "Unlimited",
        "daily_searches": 999,
        "max_leads_per_search": 250,
        "exports_per_day": 999,
        "schedules": 50,
        "google_sheets": True,
    },
}


def get_db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(str(DB_PATH))
    db.row_factory = sqlite3.Row
    _init_tables(db)
    return db


def _init_tables(db: sqlite3.Connection):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS search_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            query TEXT NOT NULL,
            limit_count INTEGER DEFAULT 20,
            results_count INTEGER DEFAULT 0,
            emails_found INTEGER DEFAULT 0,
            filters TEXT DEFAULT '{}',
            created_at REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS saved_searches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            name TEXT NOT NULL,
            query TEXT NOT NULL,
            limit_count INTEGER DEFAULT 20,
            filters TEXT DEFAULT '{}',
            created_at REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS scheduled_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            saved_search_id INTEGER,
            query TEXT NOT NULL,
            limit_count INTEGER DEFAULT 20,
            filters TEXT DEFAULT '{}',
            interval_hours INTEGER DEFAULT 24,
            last_run REAL DEFAULT 0,
            next_run REAL NOT NULL,
            active INTEGER DEFAULT 1,
            created_at REAL NOT NULL,
            FOREIGN KEY (saved_search_id) REFERENCES saved_searches(id)
        );

        CREATE TABLE IF NOT EXISTS usage_stats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            action TEXT NOT NULL,
            details TEXT DEFAULT '',
            created_at REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS user_plans (
            user_id TEXT PRIMARY KEY,
            plan TEXT DEFAULT 'free',
            activated_at REAL NOT NULL,
            expires_at REAL DEFAULT 0
        );
    """)
    db.commit()


# ============================================================
# USER PLANS & LIMITS
# ============================================================

def get_user_plan(user_id: str) -> dict:
    """Get user's current plan and limits."""
    db = get_db()
    row = db.execute("SELECT * FROM user_plans WHERE user_id = ?", (user_id,)).fetchone()
    db.close()

    if not row:
        plan_key = "free"
    else:
        plan_key = row["plan"]
        # Check expiry
        if row["expires_at"] > 0 and row["expires_at"] < time.time():
            plan_key = "free"

    plan = PLANS.get(plan_key, PLANS["free"]).copy()
    plan["key"] = plan_key
    return plan


def set_user_plan(user_id: str, plan_key: str, duration_days: int = 30):
    """Set user plan (admin function)."""
    db = get_db()
    now = time.time()
    expires = now + duration_days * 86400 if duration_days > 0 else 0
    db.execute(
        "INSERT OR REPLACE INTO user_plans (user_id, plan, activated_at, expires_at) VALUES (?, ?, ?, ?)",
        (user_id, plan_key, now, expires)
    )
    db.commit()
    db.close()


def get_daily_search_count(user_id: str) -> int:
    """Count searches today."""
    db = get_db()
    today_start = time.time() - (time.time() % 86400)
    count = db.execute(
        "SELECT COUNT(*) FROM search_history WHERE user_id = ? AND created_at > ?",
        (user_id, today_start)
    ).fetchone()[0]
    db.close()
    return count


def get_daily_export_count(user_id: str) -> int:
    """Count exports today."""
    db = get_db()
    today_start = time.time() - (time.time() % 86400)
    count = db.execute(
        "SELECT COUNT(*) FROM usage_stats WHERE user_id = ? AND action = 'export' AND created_at > ?",
        (user_id, today_start)
    ).fetchone()[0]
    db.close()
    return count


def check_search_limit(user_id: str) -> tuple[bool, str]:
    """Check if user can search. Returns (allowed, message)."""
    plan = get_user_plan(user_id)
    used = get_daily_search_count(user_id)
    limit = plan["daily_searches"]

    if used >= limit:
        return False, (
            f"🚫 Daily search limit reached ({used}/{limit}).\n\n"
            f"Your plan: *{plan['name']}*\n"
            f"Upgrade to Pro for 50 searches/day!"
        )
    remaining = limit - used
    return True, f"✅ {remaining} searches remaining today"


def check_export_limit(user_id: str) -> tuple[bool, str]:
    """Check if user can export."""
    plan = get_user_plan(user_id)
    used = get_daily_export_count(user_id)
    limit = plan["exports_per_day"]

    if used >= limit:
        return False, f"🚫 Daily export limit reached ({used}/{limit}). Upgrade to Pro!"
    return True, ""


# ============================================================
# SEARCH HISTORY
# ============================================================

def add_search_history(user_id: str, query: str, limit: int, results_count: int,
                       emails_found: int, filters: dict = None):
    db = get_db()
    db.execute(
        "INSERT INTO search_history (user_id, query, limit_count, results_count, emails_found, filters, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (user_id, query, limit, results_count, emails_found, json.dumps(filters or {}), time.time())
    )
    db.commit()
    db.close()


def get_search_history(user_id: str, limit: int = 10) -> list[dict]:
    db = get_db()
    rows = db.execute(
        "SELECT * FROM search_history WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
        (user_id, limit)
    ).fetchall()
    db.close()
    return [dict(r) for r in rows]


# ============================================================
# SAVED SEARCHES
# ============================================================

def save_search(user_id: str, name: str, query: str, limit: int, filters: dict = None) -> int:
    db = get_db()
    cursor = db.execute(
        "INSERT INTO saved_searches (user_id, name, query, limit_count, filters, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, name, query, limit, json.dumps(filters or {}), time.time())
    )
    db.commit()
    search_id = cursor.lastrowid
    db.close()
    return search_id


def get_saved_searches(user_id: str) -> list[dict]:
    db = get_db()
    rows = db.execute(
        "SELECT * FROM saved_searches WHERE user_id = ? ORDER BY created_at DESC",
        (user_id,)
    ).fetchall()
    db.close()
    return [dict(r) for r in rows]


def delete_saved_search(search_id: int, user_id: str) -> bool:
    db = get_db()
    cursor = db.execute(
        "DELETE FROM saved_searches WHERE id = ? AND user_id = ?",
        (search_id, user_id)
    )
    db.commit()
    deleted = cursor.rowcount > 0
    db.close()
    return deleted


# ============================================================
# SCHEDULED RUNS
# ============================================================

def schedule_run(user_id: str, query: str, limit: int, interval_hours: int,
                 filters: dict = None, saved_search_id: int = None) -> int:
    db = get_db()
    now = time.time()
    cursor = db.execute(
        "INSERT INTO scheduled_runs (user_id, saved_search_id, query, limit_count, filters, "
        "interval_hours, next_run, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (user_id, saved_search_id, query, limit, json.dumps(filters or {}),
         interval_hours, now + interval_hours * 3600, now)
    )
    db.commit()
    run_id = cursor.lastrowid
    db.close()
    return run_id


def get_due_schedules() -> list[dict]:
    db = get_db()
    rows = db.execute(
        "SELECT * FROM scheduled_runs WHERE active = 1 AND next_run <= ?",
        (time.time(),)
    ).fetchall()
    db.close()
    return [dict(r) for r in rows]


def update_schedule_last_run(schedule_id: int):
    db = get_db()
    now = time.time()
    row = db.execute("SELECT interval_hours FROM scheduled_runs WHERE id = ?", (schedule_id,)).fetchone()
    if row:
        next_run = now + row["interval_hours"] * 3600
        db.execute(
            "UPDATE scheduled_runs SET last_run = ?, next_run = ? WHERE id = ?",
            (now, next_run, schedule_id)
        )
        db.commit()
    db.close()


def get_user_schedules(user_id: str) -> list[dict]:
    db = get_db()
    rows = db.execute(
        "SELECT * FROM scheduled_runs WHERE user_id = ? AND active = 1 ORDER BY created_at DESC",
        (user_id,)
    ).fetchall()
    db.close()
    return [dict(r) for r in rows]


def cancel_schedule(schedule_id: int, user_id: str) -> bool:
    db = get_db()
    cursor = db.execute(
        "UPDATE scheduled_runs SET active = 0 WHERE id = ? AND user_id = ?",
        (schedule_id, user_id)
    )
    db.commit()
    ok = cursor.rowcount > 0
    db.close()
    return ok


# ============================================================
# USAGE STATS
# ============================================================

def log_usage(user_id: str, action: str, details: str = ""):
    db = get_db()
    db.execute(
        "INSERT INTO usage_stats (user_id, action, details, created_at) VALUES (?, ?, ?, ?)",
        (user_id, action, details, time.time())
    )
    db.commit()
    db.close()


def get_usage_stats(user_id: str, days: int = 30) -> dict:
    db = get_db()
    since = time.time() - days * 86400

    total_searches = db.execute(
        "SELECT COUNT(*) FROM search_history WHERE user_id = ? AND created_at > ?",
        (user_id, since)
    ).fetchone()[0]

    total_leads = db.execute(
        "SELECT COALESCE(SUM(results_count), 0) FROM search_history WHERE user_id = ? AND created_at > ?",
        (user_id, since)
    ).fetchone()[0]

    total_emails = db.execute(
        "SELECT COALESCE(SUM(emails_found), 0) FROM search_history WHERE user_id = ? AND created_at > ?",
        (user_id, since)
    ).fetchone()[0]

    total_exports = db.execute(
        "SELECT COUNT(*) FROM usage_stats WHERE user_id = ? AND action = 'export' AND created_at > ?",
        (user_id, since)
    ).fetchone()[0]

    db.close()

    return {
        "period_days": days,
        "total_searches": total_searches,
        "total_leads": total_leads,
        "total_emails": total_emails,
        "total_exports": total_exports,
    }

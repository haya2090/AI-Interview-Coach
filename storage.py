"""
storage.py
----------
Local, dependency-free persistence for completed interview sessions using
Python's built-in sqlite3. One row per completed interview; the full
per-question report is stored as JSON in `report_json` so History can
render the exact same detail view as the live report screen.

No server, no external service -- the whole database is a single file
(see config.DB_PATH) that lives next to the app.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone

from config import DB_PATH


@dataclass
class SessionSummary:
    id: int
    created_at: str
    role: str
    mode: str
    interview_type: str
    difficulty: str
    questions_attempted: int
    overall_score: int


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            role TEXT NOT NULL,
            mode TEXT NOT NULL,
            interview_type TEXT NOT NULL,
            difficulty TEXT NOT NULL,
            questions_attempted INTEGER NOT NULL,
            overall_score INTEGER NOT NULL,
            report_json TEXT NOT NULL
        )
        """
    )
    return conn


def save_session(role: str, mode: str, interview_type: str, difficulty: str, report: dict) -> int:
    conn = _connect()
    try:
        cur = conn.execute(
            """INSERT INTO sessions
               (created_at, role, mode, interview_type, difficulty, questions_attempted, overall_score, report_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
                role,
                mode,
                interview_type,
                difficulty,
                report.get("questions_attempted", 0),
                report.get("overall_score", 0),
                json.dumps(report),
            ),
        )
        conn.commit()
        if cur.lastrowid is None:
            raise RuntimeError("Failed to create interview session.")
        return cur.lastrowid
    finally:
        conn.close()


def list_sessions() -> list[SessionSummary]:
    conn = _connect()
    try:
        rows = conn.execute(
            """SELECT id, created_at, role, mode, interview_type, difficulty,
                      questions_attempted, overall_score
               FROM sessions ORDER BY created_at DESC"""
        ).fetchall()
        return [SessionSummary(*row) for row in rows]
    finally:
        conn.close()


def get_session_report(session_id: int) -> dict | None:
    conn = _connect()
    try:
        row = conn.execute("SELECT report_json FROM sessions WHERE id = ?", (session_id,)).fetchone()
        return json.loads(row[0]) if row else None
    finally:
        conn.close()


def delete_session(session_id: int) -> None:
    conn = _connect()
    try:
        conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        conn.commit()
    finally:
        conn.close()


def aggregate_metrics() -> dict:
    """Cross-session aggregates for the Performance dashboard. Returns
    empty structure (not an error) when there's no history yet."""
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT created_at, role, mode, difficulty, overall_score, report_json FROM sessions ORDER BY created_at"
        ).fetchall()
    finally:
        conn.close()

    if not rows:
        return {"sessions": [], "has_data": False}

    sessions = []
    for created_at, role, mode, difficulty, overall_score, report_json in rows:
        report = json.loads(report_json)
        sessions.append({
            "created_at": created_at,
            "role": role,
            "mode": mode,
            "difficulty": difficulty,
            "overall_score": overall_score,
            "averages": report.get("averages", {}),
            "total_filler_words": report.get("total_filler_words"),
            "average_wpm": report.get("average_wpm"),
            "total_speaking_time_seconds": report.get("total_speaking_time_seconds"),
            "per_question": report.get("per_question", []),
        })
    return {"sessions": sessions, "has_data": True}

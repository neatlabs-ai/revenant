"""REVENANT web — SQLite persistence for audit reports."""

from __future__ import annotations

import json
import os
import sqlite3
import threading

_DEFAULT = os.path.join(os.path.dirname(__file__), "revenant.db")
_lock = threading.Lock()


def _conn(path):
    c = sqlite3.connect(path, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


def init_db(path=_DEFAULT):
    with _lock, _conn(path) as c:
        c.execute("""
            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                target TEXT NOT NULL,
                final_url TEXT,
                worst_severity TEXT,
                verdict TEXT,
                engine TEXT,
                n_findings INTEGER,
                report_json TEXT NOT NULL
            )""")


def save_report(report_dict: dict, path=_DEFAULT) -> int:
    with _lock, _conn(path) as c:
        cur = c.execute(
            "INSERT INTO reports (created_at, target, final_url, worst_severity, "
            "verdict, engine, n_findings, report_json) VALUES (?,?,?,?,?,?,?,?)",
            (report_dict["generated_at"], report_dict["target"],
             report_dict.get("final_url"), report_dict["worst_severity"],
             report_dict["verdict"], report_dict.get("engine"),
             len(report_dict.get("findings", [])), json.dumps(report_dict)))
        return cur.lastrowid


def list_reports(limit=50, path=_DEFAULT):
    with _lock, _conn(path) as c:
        rows = c.execute(
            "SELECT id, created_at, target, final_url, worst_severity, verdict, "
            "engine, n_findings FROM reports ORDER BY id DESC LIMIT ?",
            (limit,)).fetchall()
        return [dict(r) for r in rows]


def get_report(report_id: int, path=_DEFAULT):
    with _lock, _conn(path) as c:
        row = c.execute("SELECT report_json FROM reports WHERE id=?",
                        (report_id,)).fetchone()
        return json.loads(row["report_json"]) if row else None


def delete_report(report_id: int, path=_DEFAULT):
    with _lock, _conn(path) as c:
        c.execute("DELETE FROM reports WHERE id=?", (report_id,))

"""SQLite memory: plans, approvals, quarantine records and an event log."""

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from .knowledge import STATE_DIR
from .models import Plan

SCHEMA = """
CREATE TABLE IF NOT EXISTS plans (
    id TEXT PRIMARY KEY, created TEXT, body TEXT, status TEXT, digest TEXT, approved TEXT);
CREATE TABLE IF NOT EXISTS actions (
    id TEXT PRIMARY KEY, plan_id TEXT, path TEXT, kind TEXT, size INTEGER,
    recipe TEXT, content_hash TEXT, status TEXT, created TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, time TEXT, event TEXT, detail TEXT);
"""


def now():
    return datetime.now().isoformat(timespec="seconds")


def digest(body):
    return hashlib.sha256(body.encode()).hexdigest()


class Store:
    def __init__(self, root):
        self.folder = Path(root) / STATE_DIR
        self.folder.mkdir(exist_ok=True)
        (self.folder / ".gitignore").write_text("*\n", encoding="utf-8")
        self.file = self.folder / "safesweep.db"
        with self._db() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.file, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def log(self, event, detail):
        with self._db() as db:
            db.execute("INSERT INTO events (time, event, detail) VALUES (?, ?, ?)", (now(), event, detail))

    def events(self, limit=50):
        with self._db() as db:
            rows = db.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,))
            return [dict(r) for r in rows]

    def save_plan(self, plan):
        with self._db() as db:
            db.execute("INSERT INTO plans VALUES (?, ?, ?, 'PROPOSED', NULL, NULL)",
                       (plan.id, now(), json.dumps(plan.to_dict(), sort_keys=True)))

    def plan_row(self, plan_id):
        with self._db() as db:
            row = db.execute("SELECT * FROM plans WHERE id = ?", (plan_id,)).fetchone()
            return dict(row) if row else None

    def latest_plan_id(self):
        with self._db() as db:
            row = db.execute("SELECT id FROM plans ORDER BY rowid DESC LIMIT 1").fetchone()
            return row["id"] if row else None

    def load_plan(self, plan_id):
        row = self.plan_row(plan_id)
        return Plan.from_dict(json.loads(row["body"])) if row else None

    def approve(self, plan_id, body, ids):
        with self._db() as db:
            db.execute("UPDATE plans SET status = 'APPROVED', digest = ?, approved = ? WHERE id = ?",
                       (digest(body), json.dumps(sorted(ids)), plan_id))

    def set_plan_status(self, plan_id, status):
        with self._db() as db:
            db.execute("UPDATE plans SET status = ? WHERE id = ?", (status, plan_id))

    def add_action(self, action_id, plan_id, item, content):
        with self._db() as db:
            db.execute("INSERT INTO actions VALUES (?, ?, ?, ?, ?, ?, ?, 'MOVING', ?, ?)",
                       (action_id, plan_id, item.path, item.kind, item.size, item.recipe, content, now(), now()))

    def set_action(self, action_id, status):
        with self._db() as db:
            db.execute("UPDATE actions SET status = ?, updated = ? WHERE id = ?", (status, now(), action_id))

    def action(self, action_id):
        with self._db() as db:
            row = db.execute("SELECT * FROM actions WHERE id = ?", (action_id,)).fetchone()
            return dict(row) if row else None

    def actions(self, status=None):
        query, args = "SELECT * FROM actions", ()
        if status:
            query, args = query + " WHERE status = ?", (status,)
        with self._db() as db:
            return [dict(r) for r in db.execute(query + " ORDER BY rowid", args)]

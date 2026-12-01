"""SQLite store (swap the DSN for Postgres later). Published test sets can never be overwritten."""
from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from .testset import FrozenError, TestSet


class Store:
    def __init__(self, path: str = "data/evalcore.db"):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        with self.lock:
            self.db.executescript("""
            CREATE TABLE IF NOT EXISTS testsets(name TEXT, version INTEGER, status TEXT, checksum TEXT, body TEXT,
                                                PRIMARY KEY(name, version));
            CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, created TEXT, app TEXT, certified INTEGER, body TEXT);
            """)

    def save_testset(self, ts: TestSet):
        with self.lock:
            row = self.db.execute("SELECT status FROM testsets WHERE name=? AND version=?", (ts.name, ts.version)).fetchone()
            if row and row[0] == "published":
                raise FrozenError(f"{ts.name}@v{ts.version} is published; it can never be overwritten")
            self.db.execute("INSERT OR REPLACE INTO testsets VALUES(?,?,?,?,?)",
                            (ts.name, ts.version, ts.status, ts.checksum, json.dumps(ts.to_dict())))
            self.db.commit()

    def get_testset(self, name: str, version: int | None = None) -> TestSet:
        with self.lock:
            if version is None:
                row = self.db.execute("SELECT body FROM testsets WHERE name=? AND status='published' ORDER BY version DESC LIMIT 1", (name,)).fetchone()
            else:
                row = self.db.execute("SELECT body FROM testsets WHERE name=? AND version=?", (name, version)).fetchone()
        if not row:
            raise KeyError(f"test set {name}@{version or 'latest'} not found")
        return TestSet.from_dict(json.loads(row[0]))

    def latest_version(self, name: str) -> int:
        with self.lock:
            row = self.db.execute("SELECT MAX(version) FROM testsets WHERE name=?", (name,)).fetchone()
        return row[0] or 0

    def list_testsets(self):
        with self.lock:
            return self.db.execute("SELECT name, version, status, checksum FROM testsets ORDER BY name, version").fetchall()

    def save_run(self, run: dict):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO runs VALUES(?,?,?,?,?)",
                            (run["run_id"], run["created"], run["app"], int(run["decision"]["certified"]), json.dumps(run)))
            self.db.commit()

    def get_run(self, run_id: str) -> dict:
        with self.lock:
            row = self.db.execute("SELECT body FROM runs WHERE id=?", (run_id,)).fetchone()
        if not row:
            raise KeyError(run_id)
        return json.loads(row[0])

    def list_runs(self):
        with self.lock:
            return self.db.execute("SELECT id, created, app, certified FROM runs ORDER BY created DESC LIMIT 50").fetchall()

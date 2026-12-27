"""Append-only run history. A run's state is always rebuilt from this, so a crash loses at most one step."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path


class Store:
    def __init__(self, path: str | Path = ":memory:"):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._lock = threading.RLock()
        self._db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, created REAL, config TEXT);
            CREATE TABLE IF NOT EXISTS events(run TEXT, seq INTEGER, at REAL, type TEXT, data TEXT, PRIMARY KEY(run, seq));
            CREATE TABLE IF NOT EXISTS spend(day TEXT, run TEXT, usd REAL);
            CREATE TABLE IF NOT EXISTS visits(who TEXT, at REAL);
        """)

    @contextmanager
    def tx(self):
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield self._db
                self._db.execute("COMMIT")
            except BaseException:
                self._db.execute("ROLLBACK")
                raise

    def create(self, run: str, config: dict) -> None:
        with self.tx() as db:
            db.execute("INSERT INTO runs VALUES(?,?,?)", (run, time.time(), json.dumps(config)))

    def config(self, run: str) -> dict | None:
        with self._lock:
            row = self._db.execute("SELECT config FROM runs WHERE id=?", (run,)).fetchone()
        return json.loads(row[0]) if row else None

    def append(self, run: str, type_: str, data: dict) -> dict:
        with self.tx() as db:
            seq = db.execute("SELECT COALESCE(MAX(seq),0)+1 FROM events WHERE run=?", (run,)).fetchone()[0]
            now = time.time()
            db.execute("INSERT INTO events VALUES(?,?,?,?,?)", (run, seq, now, type_, json.dumps(data, default=str)))
        return {"seq": seq, "at": now, "type": type_, "data": json.loads(json.dumps(data, default=str))}

    def events(self, run: str, after: int = 0) -> list[dict]:
        with self._lock:
            rows = self._db.execute("SELECT seq,at,type,data FROM events WHERE run=? AND seq>? ORDER BY seq", (run, after)).fetchall()
        return [{"seq": s, "at": a, "type": t, "data": json.loads(d)} for s, a, t, d in rows]

    def restore(self, run: str, log: list[dict]) -> None:
        """Puts back the steps a browser kept, so an interrupted run carries on instead of starting again."""
        with self.tx() as db:
            for i, e in enumerate(log, 1):
                db.execute("INSERT INTO events VALUES(?,?,?,?,?)", (run, i, float(e["at"]), e["type"], json.dumps(e["data"])))

    def add_spend(self, run: str, usd: float) -> None:
        with self.tx() as db:
            db.execute("INSERT INTO spend VALUES(?,?,?)", (time.strftime("%Y-%m-%d", time.gmtime()), run, usd))

    def spent_today(self) -> float:
        with self._lock:
            return self._db.execute("SELECT COALESCE(SUM(usd),0) FROM spend WHERE day=?", (time.strftime("%Y-%m-%d", time.gmtime()),)).fetchone()[0]

    def spent_ever(self) -> float:
        with self._lock:
            return self._db.execute("SELECT COALESCE(SUM(usd),0) FROM spend").fetchone()[0]

    def allow_visit(self, who: str, limit: int, seconds: int = 3600) -> bool:
        with self.tx() as db:
            db.execute("DELETE FROM visits WHERE at<?", (time.time() - seconds,))
            if db.execute("SELECT COUNT(*) FROM visits WHERE who=?", (who,)).fetchone()[0] >= limit:
                return False
            db.execute("INSERT INTO visits VALUES(?,?)", (who, time.time()))
            return True

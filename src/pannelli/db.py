from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from .models import Reading

COLS = Reading.columns()
SCHEMA = f"""
CREATE TABLE IF NOT EXISTS readings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  {", ".join(f"{c} {'TEXT' if c in ('thing_key','last_update','fetched_at') else 'REAL'}" for c in COLS)},
  UNIQUE(thing_key, last_update)
);
CREATE INDEX IF NOT EXISTS idx_readings_time ON readings(thing_key, last_update);
CREATE TABLE IF NOT EXISTS alarm_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  kind TEXT NOT NULL,
  detail TEXT
);
"""


class Database:
    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)

    def insert_reading(self, r: Reading) -> bool:
        """Insert; returns False if this lastUpdate was already stored (stale sample)."""
        cur = self.conn.execute(
            f"INSERT OR IGNORE INTO readings ({','.join(COLS)}) VALUES ({','.join('?' * len(COLS))})",
            [getattr(r, c) for c in COLS],
        )
        self.conn.commit()
        return cur.rowcount == 1

    def latest(self, thing_key: str) -> Reading | None:
        row = self.conn.execute(
            "SELECT * FROM readings WHERE thing_key=? ORDER BY last_update DESC LIMIT 1",
            (thing_key,),
        ).fetchone()
        return Reading(**{c: row[c] for c in COLS}) if row else None

    def log_event(self, kind: str, detail: str = "") -> None:
        self.conn.execute(
            "INSERT INTO alarm_events (ts, kind, detail) VALUES (?,?,?)",
            (datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), kind, detail),
        )
        self.conn.commit()

    def purge(self, days: int) -> None:
        if days <= 0:
            return
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.conn.execute("DELETE FROM readings WHERE last_update < ?", (cutoff,))
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()


def is_today(r: Reading, tz: str) -> bool:
    """Daily energy counters reset at midnight: flag stale data from a previous local day."""
    dt = r.last_update_dt
    if dt is None:
        return False
    z = ZoneInfo(tz)
    return dt.astimezone(z).date() == datetime.now(z).date()

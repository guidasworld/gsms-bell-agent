from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any


class BellStore:
    """Lightweight standalone SQLite store for offline-first Bell Agent operation."""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT
                );
                CREATE TABLE IF NOT EXISTS schedules (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT,
                    is_active INTEGER DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS events (
                    id TEXT PRIMARY KEY,
                    schedule_id TEXT NOT NULL,
                    time TEXT NOT NULL,
                    end_time TEXT,
                    days_of_week TEXT NOT NULL,
                    name TEXT NOT NULL,
                    event_type TEXT,
                    audio_file_name TEXT,
                    volume INTEGER DEFAULT 100,
                    is_muted INTEGER DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS holidays (
                    id TEXT PRIMARY KEY,
                    date TEXT UNIQUE NOT NULL,
                    description TEXT
                );
                CREATE TABLE IF NOT EXISTS sound_themes (
                    id TEXT PRIMARY KEY,
                    department TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    audio_file_name TEXT NOT NULL,
                    sha256 TEXT,
                    play_duration_seconds INTEGER DEFAULT 5,
                    loop_playback INTEGER DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS pending_pushes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    payload_json TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                """
            )

    def get_meta(self, key: str, default: str = "") -> str:
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
            return row["value"] if row and row["value"] is not None else default

    def set_meta(self, key: str, value: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO meta (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )

    def apply_snapshot(self, snapshot: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM schedules")
            conn.execute("DELETE FROM events")
            conn.execute("DELETE FROM holidays")
            conn.execute("DELETE FROM sound_themes")

            for s in snapshot.get("schedules", []):
                conn.execute(
                    "INSERT INTO schedules (id, name, description, is_active) VALUES (?, ?, ?, ?)",
                    (s["id"], s["name"], s.get("description"), int(bool(s.get("is_active")))),
                )
            for e in snapshot.get("events", []):
                conn.execute(
                    "INSERT INTO events (id, schedule_id, time, end_time, days_of_week, name, "
                    "event_type, audio_file_name, volume, is_muted) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        e["id"],
                        e["schedule_id"],
                        e["time"],
                        e.get("end_time"),
                        e["days_of_week"],
                        e["name"],
                        e.get("event_type"),
                        e.get("audio_file_name"),
                        int(e.get("volume") or 100),
                        int(bool(e.get("is_muted"))),
                    ),
                )
            for h in snapshot.get("holidays", []):
                if h.get("date"):
                    conn.execute(
                        "INSERT OR REPLACE INTO holidays (id, date, description) VALUES (?, ?, ?)",
                        (h.get("id") or h["date"], h["date"], h.get("description")),
                    )
            for t in snapshot.get("themes", []):
                conn.execute(
                    "INSERT INTO sound_themes (id, department, event_type, audio_file_name, "
                    "sha256, play_duration_seconds, loop_playback) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        t["id"],
                        t["department"],
                        t["event_type"],
                        t.get("audio_file_name") or "",
                        t.get("sha256"),
                        int(t.get("play_duration_seconds") or 5),
                        int(bool(t.get("loop_playback"))),
                    ),
                )
            if snapshot.get("sync_version"):
                conn.execute(
                    "INSERT INTO meta (key, value) VALUES ('sync_version', ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (snapshot["sync_version"],),
                )

    def get_active_schedule(self) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM schedules WHERE is_active = 1 LIMIT 1"
            ).fetchone()
            return dict(row) if row else None

    def get_events_for_schedule(self, schedule_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM events WHERE schedule_id = ?", (schedule_id,)
            ).fetchall()
            return [dict(r) for r in rows]

    def is_holiday(self, iso_date: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM holidays WHERE date = ? LIMIT 1", (iso_date,)
            ).fetchone()
            return dict(row) if row else None

    def get_sound_theme(self, department: str, event_type: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM sound_themes WHERE department = ? AND event_type = ? LIMIT 1",
                (department, event_type),
            ).fetchone()
            return dict(row) if row else None

    def list_themes(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM sound_themes").fetchall()
            return [dict(r) for r in rows]

    def queue_push(self, payload: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO pending_pushes (payload_json) VALUES (?)",
                (json.dumps(payload),),
            )

    def get_pending_pushes(self) -> list[tuple[int, dict[str, Any]]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, payload_json FROM pending_pushes ORDER BY id ASC"
            ).fetchall()
            return [(r["id"], json.loads(r["payload_json"])) for r in rows]

    def delete_pending_push(self, push_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM pending_pushes WHERE id = ?", (push_id,))

    @staticmethod
    def file_sha256(path: Path) -> str | None:
        if not path.is_file():
            return None
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()

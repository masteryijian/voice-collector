from __future__ import annotations

import sqlite3
from pathlib import Path


SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;
CREATE TABLE IF NOT EXISTS clips (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  started_at TEXT NOT NULL,
  ended_at TEXT NOT NULL,
  duration_ms INTEGER NOT NULL,
  audio_path TEXT NOT NULL UNIQUE,
  format TEXT NOT NULL,
  vad_peak REAL NOT NULL,
  device_name TEXT,
  transcript TEXT,
  transcription_status TEXT NOT NULL DEFAULT 'pending',
  transcription_attempts INTEGER NOT NULL DEFAULT 0,
  transcription_error TEXT,
  transcribed_at TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS clips_started_at_idx ON clips(started_at DESC);
CREATE TABLE IF NOT EXISTS settings (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
INSERT OR IGNORE INTO settings(key, value) VALUES ('paused', '0');
CREATE TABLE IF NOT EXISTS heartbeat (
  service TEXT PRIMARY KEY,
  updated_at TEXT NOT NULL,
  detail TEXT
);
CREATE TABLE IF NOT EXISTS service_processes (
  service TEXT PRIMARY KEY,
  pid INTEGER,
  state TEXT NOT NULL,
  restart_count INTEGER NOT NULL DEFAULT 0,
  started_at TEXT,
  stopped_at TEXT,
  last_exit_code INTEGER,
  last_error TEXT,
  updated_at TEXT NOT NULL
);
"""


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    # Existing installations need additive migrations because CREATE TABLE IF
    # NOT EXISTS does not add newly introduced columns.
    columns = {row[1] for row in db.execute("PRAGMA table_info(clips)")}
    migrations = {
        "transcript": "ALTER TABLE clips ADD COLUMN transcript TEXT",
        "transcription_status": "ALTER TABLE clips ADD COLUMN transcription_status TEXT NOT NULL DEFAULT 'pending'",
        "transcription_attempts": "ALTER TABLE clips ADD COLUMN transcription_attempts INTEGER NOT NULL DEFAULT 0",
        "transcription_error": "ALTER TABLE clips ADD COLUMN transcription_error TEXT",
        "transcribed_at": "ALTER TABLE clips ADD COLUMN transcribed_at TEXT",
    }
    for name, sql in migrations.items():
        if name not in columns:
            db.execute(sql)
    db.commit()
    return db


def is_paused(db: sqlite3.Connection) -> bool:
    row = db.execute("SELECT value FROM settings WHERE key='paused'").fetchone()
    return bool(row and row[0] == "1")


def set_paused(db: sqlite3.Connection, paused: bool) -> None:
    db.execute(
        "INSERT INTO settings(key,value) VALUES('paused',?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        ("1" if paused else "0",),
    )
    db.commit()

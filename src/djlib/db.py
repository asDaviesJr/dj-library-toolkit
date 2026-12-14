"""SQLite storage for scan results and duplicate decisions."""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tracks (
    id                  INTEGER PRIMARY KEY,
    path                TEXT NOT NULL UNIQUE,
    rel_path            TEXT NOT NULL,
    filename            TEXT NOT NULL,
    ext                 TEXT NOT NULL,
    size                INTEGER NOT NULL,
    content_hash        TEXT,
    artist              TEXT,
    title               TEXT,
    album               TEXT,
    genre               TEXT,
    duration            REAL,
    bitrate             INTEGER,
    sample_rate         INTEGER,
    advisory            TEXT,
    kind                TEXT NOT NULL,
    kind_reason         TEXT,
    quality             TEXT,
    quality_reason      TEXT,
    explicit            TEXT,
    explicit_confidence TEXT,
    explicit_evidence   TEXT,
    download_hits       TEXT,
    mismatch            INTEGER,
    mismatch_score      REAL,
    rb_match            TEXT,
    play_count          INTEGER NOT NULL DEFAULT 0,
    rating              INTEGER NOT NULL DEFAULT 0,
    bpm                 TEXT,
    musical_key         TEXT,
    dup_group           TEXT,
    decision            TEXT,
    decision_rule       TEXT,
    decision_reason     TEXT,
    decision_flags      TEXT
);
CREATE INDEX IF NOT EXISTS idx_tracks_kind ON tracks(kind);
CREATE INDEX IF NOT EXISTS idx_tracks_hash ON tracks(content_hash);
CREATE INDEX IF NOT EXISTS idx_tracks_group ON tracks(dup_group);
"""


def connect(path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def set_meta(conn: sqlite3.Connection, values: dict[str, object]) -> None:
    conn.executemany(
        "INSERT INTO meta(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        [(k, str(v)) for k, v in values.items()],
    )


def get_meta(conn: sqlite3.Connection) -> dict[str, str]:
    return {row["key"]: row["value"] for row in conn.execute("SELECT key, value FROM meta")}

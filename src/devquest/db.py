"""SQLite storage."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from . import DevQuestError, paths

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS plan_versions (
    id INTEGER PRIMARY KEY, sha TEXT NOT NULL, toml TEXT NOT NULL,
    applied_at TEXT NOT NULL, effective_from TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS topics (
    id TEXT PRIMARY KEY, title TEXT NOT NULL, area TEXT NOT NULL,
    source TEXT NOT NULL, created_on TEXT NOT NULL, archived_on TEXT);
CREATE TABLE IF NOT EXISTS daily_tasks (
    day TEXT NOT NULL, slot INTEGER NOT NULL, task_type TEXT NOT NULL,
    topic_id TEXT NOT NULL DEFAULT '', item_id TEXT NOT NULL DEFAULT '',
    attempt_id TEXT, PRIMARY KEY (day, slot));
CREATE TABLE IF NOT EXISTS attempts (
    id TEXT PRIMARY KEY, day TEXT NOT NULL, created_at TEXT NOT NULL,
    task_type TEXT NOT NULL, topic_id TEXT NOT NULL DEFAULT '',
    area TEXT NOT NULL DEFAULT '', item_id TEXT NOT NULL DEFAULT '',
    difficulty TEXT NOT NULL DEFAULT '', result TEXT NOT NULL,
    hints INTEGER NOT NULL DEFAULT 0, minutes INTEGER NOT NULL DEFAULT 0,
    score REAL, notes TEXT NOT NULL DEFAULT '', base_xp INTEGER NOT NULL DEFAULT 0,
    plan_sha TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT 'cli');
CREATE TABLE IF NOT EXISTS proofs (
    attempt_id TEXT PRIMARY KEY REFERENCES attempts(id), kind TEXT NOT NULL,
    fingerprint TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS attempt_topics (
    attempt_id TEXT NOT NULL REFERENCES attempts(id), topic_id TEXT NOT NULL,
    area TEXT NOT NULL DEFAULT '', role TEXT NOT NULL,
    PRIMARY KEY (attempt_id, topic_id, role));
CREATE TABLE IF NOT EXISTS checks (
    id TEXT PRIMARY KEY, day TEXT NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL,
    minutes INTEGER NOT NULL DEFAULT 0, postponed_to TEXT);
CREATE TABLE IF NOT EXISTS check_scores (
    check_id TEXT NOT NULL REFERENCES checks(id), skill_id TEXT NOT NULL,
    score REAL NOT NULL, PRIMARY KEY (check_id, skill_id));
CREATE TABLE IF NOT EXISTS check_answers (
    check_id TEXT NOT NULL REFERENCES checks(id), n INTEGER NOT NULL,
    skill_id TEXT NOT NULL, question TEXT NOT NULL, answer TEXT NOT NULL,
    PRIMARY KEY (check_id, n));
CREATE TABLE IF NOT EXISTS message_history (
    category TEXT NOT NULL, message_id TEXT NOT NULL, shown_at TEXT NOT NULL);
"""


class NotInitialised(DevQuestError):
    """Raised when there is no database yet."""


def connect(create: bool = False) -> sqlite3.Connection:
    path = paths.database()
    if not path.exists():
        if not create:
            raise NotInitialised("DevQuest isn't set up yet. Run: quest init")
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if create:
        conn.executescript(SCHEMA)
        set_meta(conn, "schema_version", str(SCHEMA_VERSION))
        conn.commit()
    return conn


@contextmanager
def session(create: bool = False) -> Iterator[sqlite3.Connection]:
    """Open the database, commit on success, roll back on any error, then close."""
    conn = connect(create)
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def get_meta(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?) "
        "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
        (key, value),
    )

"""Greetings and other lines, from a `messages.toml` the user can edit."""

import hashlib
import random
import sqlite3
import tomllib
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path

from . import paths

NO_REPEAT = 10


def user_file() -> Path:
    return paths.home() / "messages.toml"


def _packaged() -> str:
    return (resources.files("devquest") / "data" / "messages.toml").read_text(encoding="utf-8")


def install_user_file() -> None:
    """Put an editable copy in the data folder, without replacing one already there."""
    if not user_file().exists():
        paths.write_text(user_file(), _packaged())


def _lines(text: str) -> dict[str, list[str]]:
    return {
        name: [line for line in table.get("lines", []) if isinstance(line, str) and line.strip()]
        for name, table in tomllib.loads(text).items() if isinstance(table, dict)
    }


def load() -> dict[str, list[str]]:
    """The user's lines, falling back to the built-in ones for anything missing or broken."""
    found = _lines(_packaged())
    try:
        custom = _lines(paths.read_text(user_file()))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError, AttributeError, TypeError):
        return found
    found.update({name: lines for name, lines in custom.items() if lines})
    return found


def pick(conn: sqlite3.Connection, category: str, rng: random.Random | None = None) -> str:
    """A line from a category that wasn't among the last 10 shown."""
    lines = load().get(category, [])
    if not lines:
        return ""
    ids = {hashlib.sha1(line.encode("utf-8")).hexdigest()[:12]: line for line in lines}
    recent = [r["message_id"] for r in conn.execute(
        "SELECT message_id FROM message_history WHERE category = ? ORDER BY rowid DESC LIMIT ?",
        (category, min(NO_REPEAT, len(ids) - 1)))]
    chosen = (rng or random).choice([i for i in ids if i not in recent] or list(ids))
    conn.execute("INSERT INTO message_history VALUES (?, ?, ?)",
                 (category, chosen, datetime.now(UTC).isoformat()))
    conn.execute(
        "DELETE FROM message_history WHERE category = ? AND rowid NOT IN ("
        "SELECT rowid FROM message_history WHERE category = ? ORDER BY rowid DESC LIMIT ?)",
        (category, category, NO_REPEAT))
    return ids[chosen]

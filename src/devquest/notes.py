"""The player's own notes: one Markdown file per topic in the data folder.

A note is kept as typed. It earns no XP and Claude isn't involved.
"""

import re
import sqlite3
from datetime import date, datetime
from pathlib import Path

from . import DevQuestError, paths
from . import plan as plans

ENTRY = re.compile(r"(?m)^(?=## \d{4}-\d\d-\d\d$)")  # where each dated note starts


def file(topic_id: str) -> Path:
    if topic_id != plans.slugify(topic_id):  # also keeps an imported id inside the folder
        raise DevQuestError(f"Not a topic id: {topic_id}")
    return paths.home() / "notes" / f"{topic_id}.md"


def _entries(text: str) -> list[str]:
    return [part.strip() for part in ENTRY.split(text) if part.startswith("## ")]


def read(topic_id: str) -> str:
    """The dated notes of a topic, oldest first. Empty when there are none."""
    target = file(topic_id)
    return "\n\n".join(_entries(paths.read_text(target))) if target.exists() else ""


def counts() -> dict[str, int]:
    """`{topic id: how many notes}` for the topics that have any."""
    folder = paths.home() / "notes"
    found = {f.stem: len(_entries(paths.read_text(f))) for f in sorted(folder.glob("*.md"))
             if f.stem == plans.slugify(f.stem)}
    return {topic: count for topic, count in found.items() if count}


def find(conn: sqlite3.Connection, name: str) -> sqlite3.Row | None:
    """A topic by id or title, whatever the capitals."""
    wanted = name.strip().casefold()
    rows = conn.execute("SELECT * FROM topics ORDER BY rowid").fetchall()
    for row in rows:
        if wanted in (row["id"], row["title"].casefold()):
            return row
    slug = plans.slugify(name)
    return next((row for row in rows if row["id"] == slug), None)


def topic_for(conn: sqlite3.Connection, name: str, day: date) -> sqlite3.Row:
    """The topic a note belongs to, added as your own topic when it's new."""
    found = find(conn, name)
    if found:
        return found
    if not re.search(r"[A-Za-z0-9]", name):
        raise DevQuestError("Give the topic a name with some letters a-z or digits in it.")
    topic_id = plans.slugify(name)
    conn.execute("INSERT INTO topics (id, title, area, source, created_on) VALUES "
                 "(?, ?, 'General', 'user', ?)", (topic_id, name.strip(), day.isoformat()))
    return find(conn, topic_id)


def add(topic_id: str, title: str, text: str, day: date) -> Path:
    text = text.strip()
    if not text:
        raise DevQuestError("The note is empty.")
    target = file(topic_id)
    old = paths.read_text(target).rstrip() if target.exists() else f"# {title}"
    paths.write_text(target, f"{old}\n\n## {day.isoformat()}\n{text}\n")
    return target


def replace(topic_id: str, title: str, text: str, day: date) -> Path:
    """Save the edited notes of a topic. The version before goes to the backups folder."""
    text = text.strip()
    if not text:
        raise DevQuestError("The note is empty.")
    if not ENTRY.match(text):  # text above the first date would otherwise never be shown
        text = f"## {day.isoformat()}\n{text}"
    target = file(topic_id)
    if target.exists():
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        paths.write_text(paths.backups() / f"note-{topic_id}-{stamp}.md", paths.read_text(target))
    paths.write_text(target, f"# {title}\n\n{text}\n")
    return target


def everything() -> dict[str, str]:
    """Every topic's notes, for an export."""
    return {topic: paths.read_text(file(topic)) for topic in counts()}


def merge(topic_id: str, text: str) -> int:
    """Add the dated notes that aren't here yet, and return how many."""
    target = file(topic_id)
    if not target.exists():
        paths.write_text(target, text)
        return len(_entries(text))
    old = paths.read_text(target)
    new = [entry for entry in _entries(text) if entry not in _entries(old)]
    if new:
        paths.write_text(target, "\n\n".join([old.rstrip(), *new]) + "\n")
    return len(new)

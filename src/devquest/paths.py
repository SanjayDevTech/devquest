"""Where DevQuest keeps its files. `DEVQUEST_HOME` overrides the data folder."""

import os
from pathlib import Path

from platformdirs import user_data_dir


def home() -> Path:
    override = os.environ.get("DEVQUEST_HOME")
    if override:
        return Path(override).expanduser().resolve()
    return Path(user_data_dir("devquest", appauthor=False))


def database() -> Path:
    return home() / "devquest.db"


def plan_file() -> Path:
    return home() / "plan.toml"


def backups() -> Path:
    return home() / "backups"


def arena() -> Path:
    return home() / "arena"


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def read_text(path: Path) -> str:
    """Read UTF-8, accepting the byte order mark that Windows editors may add."""
    return path.read_text(encoding="utf-8-sig")

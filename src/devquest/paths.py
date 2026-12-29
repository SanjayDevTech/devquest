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


# Sign-ins that Claude Code is never allowed to read.
SECRET_FILES = ("leetcode.session", "board.token")


def secret_read_rules() -> list[str]:
    return [f"Read(//**/{name})" for name in SECRET_FILES]


def write_private(path: Path, text: str) -> None:
    """Write a file only its owner can read."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # Created private on Linux. On Windows the user's own AppData folder protects it.
    handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(text)


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def read_text(path: Path) -> str:
    """Read UTF-8, accepting the byte order mark that Windows editors may add."""
    return path.read_text(encoding="utf-8-sig")

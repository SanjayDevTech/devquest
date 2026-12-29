"""An optional one-line reminder when the player starts Claude Code on other work.

It is a SessionStart hook in their own Claude Code settings, added only when they turn it on.
The hook answers with `systemMessage`, which is shown to the player and not given to Claude.
"""

import json
import os
from datetime import date, datetime
from pathlib import Path

from . import DevQuestError, attempts, db, paths, plan, today


def hook() -> dict:
    """The hook for this system. It does nothing, silently, once DevQuest is uninstalled."""
    if os.name == "nt":
        shell, command = "powershell", ("if (Get-Command quest.exe -ErrorAction SilentlyContinue) "
                                        "{ quest.exe nudge show }")
    else:
        shell, command = "bash", "command -v quest >/dev/null 2>&1 && quest nudge show || true"
    return {"type": "command", "shell": shell, "command": command, "timeout": 10}


WHEN = "startup|resume|clear"  # not after compaction, which comes mid-task
INSIDE = "DEVQUEST_RUNNING"  # set on the Claude that DevQuest itself starts


def settings_file() -> Path:
    folder = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(folder) if folder else Path.home() / ".claude") / "settings.json"


def _read() -> dict:
    """The player's settings. A file that can't be understood is never rewritten."""
    path = settings_file()
    if not path.exists():
        return {}
    try:
        found = json.loads(paths.read_text(path) or "{}")
        starts = found.get("hooks", {}).get("SessionStart", [])
        if not isinstance(starts, list) or not all(
                isinstance(group, dict) and isinstance(group.get("hooks", []), list)
                for group in starts):
            raise ValueError
    except (OSError, UnicodeDecodeError, ValueError, AttributeError):
        raise DevQuestError(f"Can't read {path}, so it was left alone.") from None
    return found


def _write(settings: dict, now: datetime) -> None:
    path = settings_file()
    if path.exists():
        stamp = now.strftime("%Y%m%d-%H%M%S-%f")
        paths.write_text(paths.backups() / f"claude-settings-{stamp}.json", paths.read_text(path))
    paths.write_text(path, json.dumps(settings, indent=2, ensure_ascii=False) + "\n")


def _ours(entry: object) -> bool:
    """Any reminder of DevQuest's, however an earlier version or another system wrote it."""
    command = str(entry.get("command", "")) if isinstance(entry, dict) else ""
    return "quest" in command and "nudge show" in command


def _found(settings: dict) -> list:
    return [entry for group in settings.get("hooks", {}).get("SessionStart", [])
            for entry in group.get("hooks", []) if _ours(entry)]


def _remove(settings: dict) -> None:
    """Take out DevQuest's own hooks and nothing else."""
    if not _found(settings):
        return
    groups = []
    for group in settings["hooks"]["SessionStart"]:
        kept = [entry for entry in group.get("hooks", []) if not _ours(entry)]
        if len(kept) == len(group.get("hooks", [])):
            groups.append(group)
        elif kept:
            groups.append({**group, "hooks": kept})
    if groups:
        settings["hooks"]["SessionStart"] = groups
    else:
        del settings["hooks"]["SessionStart"]
        if not settings["hooks"]:
            del settings["hooks"]


def is_on() -> bool:
    try:
        return bool(_found(_read()))
    except DevQuestError:
        return False


def turn_on(now: datetime) -> None:
    """Leave exactly one reminder hook."""
    settings = _read()
    if _found(settings) == [hook()]:
        return
    _remove(settings)
    settings.setdefault("hooks", {}).setdefault("SessionStart", []).append(
        {"matcher": WHEN, "hooks": [hook()]})
    _write(settings, now)


def turn_off(now: datetime) -> None:
    settings = _read()
    if _found(settings):
        _remove(settings)
        _write(settings, now)


def line(day: date) -> str:
    """What to say now, or nothing: once a day, and only while quests are left."""
    if os.environ.get(INSIDE) or Path.cwd().resolve().is_relative_to(paths.home().resolve()):
        return ""
    with db.session() as conn:
        loaded = plan.load_active(conn, day)
        if loaded is None or db.get_meta(conn, "nudged_on") == day.isoformat():
            return ""
        left = sum(not q["done"] for q in today.ensure(conn, *loaded, day))
        if not left:
            return ""
        db.set_meta(conn, "nudged_on", day.isoformat())
        streak = attempts.streak(conn, day)
    days = f" · streak {streak} day{'' if streak == 1 else 's'}" if streak else ""
    quests = "quest" if left == 1 else "quests"
    return f"DevQuest: {left} {quests} left today{days}. Type quest in a terminal for a break."

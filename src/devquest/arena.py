"""The arena folder, where `quest play` starts Claude Code with DevQuest's own settings."""

import json
from pathlib import Path

from . import paths

# Only commands that read. `quest log` can run test commands, so it always asks.
READ_COMMANDS = ("quest stats", "quest today", "quest due", "quest plan show",
                 "quest plan path", "quest topic list")


def allow_rules() -> list[str]:
    return [f"{tool}({command} *)" for command in READ_COMMANDS
            for tool in ("Bash", "PowerShell")]


def ensure() -> Path:
    """Create or refresh the arena. Settings the user added there are kept."""
    folder = paths.arena()
    target = folder / ".claude" / "settings.json"
    settings: dict = {}
    if target.exists():
        try:
            settings = json.loads(paths.read_text(target))
        except (json.JSONDecodeError, UnicodeDecodeError):
            paths.write_text(target.with_suffix(".json.bak"),
                             target.read_text(encoding="utf-8", errors="replace"))
        if not isinstance(settings, dict):
            settings = {}
    permissions = settings.setdefault("permissions", {})
    allow = permissions.setdefault("allow", [])
    allow += [rule for rule in allow_rules() if rule not in allow]
    paths.write_text(target, json.dumps(settings, indent=2) + "\n")
    return folder

"""The arena folder, where `quest play` starts Claude Code with DevQuest's own settings."""

import json
from pathlib import Path

from . import messages, paths

# Only commands that read. `quest log` can run test commands, so it always asks.
READ_COMMANDS = ("quest stats", "quest today", "quest due", "quest plan show",
                 "quest plan path", "quest topic list", "quest progress")


# Allowed only exactly as written: with more arguments they could write files.
EXACT_COMMANDS = ("quest report", "quest report --json", "quest report --period week",
                  "quest report --period month", "quest report --period all",
                  "quest report --period week --json", "quest report --period month --json",
                  "quest report --period all --json")


def allow_rules() -> list[str]:
    patterns = [f"{command} *" for command in READ_COMMANDS] + list(EXACT_COMMANDS)
    return [f"{tool}({pattern})" for pattern in patterns for tool in ("Bash", "PowerShell")]


def game_settings() -> dict:
    """Spinner texts, tips and the status line."""
    lines = messages.load()
    return {
        "spinnerVerbs": {"mode": "replace", "verbs": lines.get("loading", [])},
        "spinnerTipsOverride": {"tips": lines.get("tip", []), "excludeDefault": False},
        "statusLine": {"type": "command", "command": "quest statusline", "padding": 0},
    }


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
    messages.install_user_file()
    settings.update(game_settings())
    paths.write_text(target, json.dumps(settings, indent=2) + "\n")
    return folder

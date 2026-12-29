"""`quest doctor`: say what DevQuest needs and what is missing. It reports, and never repairs.

A required check is something the game can't run without. The rest are warnings.
"""

import json
import os
import shutil
import sqlite3
import sys
from dataclasses import dataclass
from datetime import date
from importlib import resources
from pathlib import Path

from . import DevQuestError, arena, db, paths, tutor, update
from . import plan as plans

# The skills install.py adds. A test keeps this equal to what build_skills.py builds.
SKILLS = ("quest", "quest-boss", "quest-check", "quest-duel", "quest-learn", "quest-menu",
          "quest-plan", "quest-report", "quest-review", "quest-setup")
DATA_FILES = ("messages.toml", "output-style.md", "plan_format.md",
              "templates/interview-prep.toml", "templates/blank.toml",
              "fonts/Poppins-Regular.ttf", "fonts/Poppins-Bold.ttf",
              "fonts/NotoSans-Regular.ttf", "fonts/NotoSans-Bold.ttf")


@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""
    fix: str = ""
    required: bool = True


def skills_folder() -> Path:
    config = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(config) if config else Path.home() / ".claude") / "skills"


def _python() -> Check:
    found = ".".join(str(part) for part in sys.version_info[:3])
    return Check("Python 3.12 or newer", sys.version_info >= (3, 12), found,
                 "Install Python 3.12, then install DevQuest again.")


def _claude() -> list[Check]:
    found = shutil.which("claude")
    checks = [Check("Claude Code", bool(found), "" if found else "'claude' isn't on PATH",
                    "Install it: https://code.claude.com/docs/en/setup")]
    if found:
        signed_in = tutor.signed_in()
        checks.append(Check(
            "Signed in to Claude Code", bool(signed_in),
            "couldn't be checked" if signed_in is None else "",
            "Run claude, then type /login.", required=signed_in is not None))
    return checks


def _tools() -> list[Check]:
    wanted = (("git", "needed to prove work with a commit", "https://git-scm.com/downloads"),
              ("uv", "needed to install and update", "https://docs.astral.sh/uv/"),
              ("npx", "optional: one-line updates and the LeetCode MCP server",
               "https://nodejs.org/"))
    return [Check(name, bool(shutil.which(name)), "" if shutil.which(name) else why,
                  f"Install it: {where}", required=False) for name, why, where in wanted]


def _skills() -> Check:
    """Only playing inside Claude Code needs them."""
    wanted = f"version {update.current()}"
    missing, other, old = [], [], []
    for name in SKILLS:
        folder = skills_folder() / name
        marker = folder / ".devquest-skill"
        if not (folder / "SKILL.md").is_file():
            missing.append(name)
        elif not marker.is_file():
            other.append(name)
        elif wanted not in marker.read_text(encoding="utf-8", errors="replace").splitlines():
            old.append(name)
    found = [f"{words}: {', '.join(names)}" for words, names in
             (("missing", missing), ("not installed by DevQuest", other),
              ("from another version", old)) if names]
    fix = "Rename or remove the skills DevQuest didn't install, then run: quest update" \
        if other else "Run: quest update"
    return Check("Skills for Claude Code", not found, "; ".join(found), fix, required=False)


def _arena() -> Check:
    file = paths.arena() / ".claude" / "settings.json"
    try:
        allowed = json.loads(paths.read_text(file))["permissions"]["allow"]
        ok = all(rule in allowed for rule in arena.allow_rules())
    except (OSError, ValueError, KeyError, TypeError):
        ok = False
    return Check("Settings for playing inside Claude Code", ok, "" if ok else str(file),
                 "Run: quest play --classic (it writes them again)", required=False)


def _data() -> list[Check]:
    """The database, the plan in it and, with both, whether there is a newer version."""
    name, fix = "Your data", "Run: quest"
    if not paths.database().exists():
        return [Check(name, False, "not set up yet", fix)]
    broken = f"Restore an export with: quest import FILE ({paths.database()} is damaged)"
    day = date.today()
    try:
        with db.session() as conn:
            if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                return [Check(name, False, "the database is damaged", broken)]
            checks = [Check(name, True, str(paths.home()))]
            row = plans.latest(conn)  # it may only start later
            if row is None:
                checks.append(Check("Your plan", False, "no plan yet", fix))
            else:
                try:
                    plans.parse(row["toml"])
                    checks.append(Check("Your plan", True))
                except DevQuestError as error:
                    checks.append(Check("Your plan", False, str(error), "Run: quest plan"))
            newer = update.available(conn, day)
            checks.append(Check("Up to date", not newer,
                                f"{newer} is available" if newer else "", "Run: quest update",
                                required=False))
    except sqlite3.Error as error:
        return [Check(name, False, str(error), broken)]
    return checks


def _files() -> Check:
    folder = resources.files("devquest") / "data"
    missing = [name for name in DATA_FILES if not (folder / name).is_file()]
    return Check("DevQuest's own files", not missing, ", ".join(missing), "Run: quest update")


def run() -> list[Check]:
    return [_python(), *_claude(), _files(), *_data(), *_tools(), _skills(), _arena()]


def passed(checks: list[Check]) -> bool:
    return all(check.ok for check in checks if check.required)


def lines(checks: list[Check]) -> list[str]:
    found = []
    for check in checks:
        mark = "ok  " if check.ok else "FAIL" if check.required else "warn"
        found.append(f"{mark}  {check.name}" + (f" ({check.detail})" if check.detail else ""))
        if not check.ok:
            found.append(f"      {check.fix}")
    return found

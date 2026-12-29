"""Notice a newer DevQuest on GitHub, and install it when asked.

The check reads one public file at most once a day and sends nothing about the player.
"""

import os
import shutil
import sqlite3
import subprocess
import sys
import tomllib
import urllib.request
from datetime import date
from importlib import metadata
from pathlib import Path

from . import DevQuestError, db, ui

SOURCE = "github:SanjayDevTech/devquest"
VERSION_URL = "https://raw.githubusercontent.com/SanjayDevTech/devquest/main/pyproject.toml"


def current() -> str:
    return metadata.version("devquest")


def _parts(version: str) -> tuple[int, ...]:
    try:
        return tuple(int(part) for part in version.split("."))
    except ValueError:
        return ()


def fetch() -> str:
    """The version on GitHub, or empty when it can't be read."""
    request = urllib.request.Request(VERSION_URL, headers={"User-Agent": "devquest"})
    try:
        with urllib.request.urlopen(request, timeout=3) as response:
            data = tomllib.loads(response.read(20_000).decode("utf-8"))
        return str(data["project"]["version"])
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def enabled(conn: sqlite3.Connection) -> bool:
    return ("DEVQUEST_NO_UPDATE_CHECK" not in os.environ
            and db.get_meta(conn, "update_check", "on") == "on")


def available(conn: sqlite3.Connection, day: date) -> str:
    """A newer version's number, or empty. Looks online at most once a day."""
    if not enabled(conn):
        return ""
    if db.get_meta(conn, "update_checked") != day.isoformat():
        db.set_meta(conn, "update_latest", fetch() or db.get_meta(conn, "update_latest"))
        db.set_meta(conn, "update_checked", day.isoformat())
    latest = db.get_meta(conn, "update_latest")
    return latest if _parts(latest) > _parts(current()) else ""


# Runs outside DevQuest's own environment, which Windows locks while quest is open.
HELPER = """
import subprocess, sys, time
time.sleep(3)
code = subprocess.call(sys.argv[1:])
print("\\nDevQuest is updated. Run: quest" if code == 0 else "\\nThe update failed. See above.")
try:
    input("Press Enter to close. ")
except EOFError:
    pass
"""


def install() -> None:
    """Install the latest version with the same command a new user runs."""
    os.chdir(Path.home())  # so a program planted in the current folder is never picked up
    npx = shutil.which("npx")
    if not npx:
        raise DevQuestError("Updating needs Node.js (npx). Or pull the repository and run: "
                            "uv run install.py")
    command = [npx, "--yes", SOURCE]
    if os.name != "nt":
        if subprocess.call(command) != 0:
            raise DevQuestError("The update failed. See above.")
        return
    base = getattr(sys, "_base_executable", sys.executable)
    subprocess.Popen([base, "-I", "-c", HELPER, *command],
                     creationflags=subprocess.CREATE_NEW_CONSOLE)
    ui.say("The update is running in a new window. DevQuest will close so it can be replaced.")

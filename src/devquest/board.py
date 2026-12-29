"""The optional leaderboards: what is sent, the server calls, sign-in and sync.

Off until the player signs in. Only the dates, kinds and scrambled ids of attempts
that earned XP leave the computer; the server does the scoring.
"""

import hashlib
import json
import os
import secrets
import sqlite3
import threading
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from . import DevQuestError, db, paths

URL = "https://devquest.sanjay.workers.dev"
SITE = "https://devquest-claude.pages.dev"
MOTTO = "Please don't cheat. DevQuest is just for fun and learning."
QUICK = 3  # seconds a background upload may take
WAIT = 10  # seconds for something the player asked for
RETRY = timedelta(minutes=10)
DAYS_SENT = 4  # the server takes three days back; one more covers time zones
KINDS = ("concept", "duel", "build", "review", "learned")


class BoardError(DevQuestError):
    """The leaderboard server refused, or couldn't be reached."""


class SignedOut(BoardError):
    """The server no longer accepts this computer's token."""


def server() -> str:
    """`DEVQUEST_BOARD_URL` points at a local server for development."""
    return os.environ.get("DEVQUEST_BOARD_URL", URL).rstrip("/")


def site() -> str:
    return os.environ.get("DEVQUEST_SITE_URL", SITE).rstrip("/")


def token_file() -> Path:
    """A file rather than the database, so it can never end up in an export."""
    return paths.home() / "board.token"


def token() -> str:
    """This computer's sign-in, or empty. Never given to a server other than its own."""
    try:
        lines = paths.read_text(token_file()).split()
    except (OSError, UnicodeDecodeError):
        return ""
    return lines[1] if len(lines) == 2 and lines[0] == server() else ""


def clean(text: object) -> str:
    """Text from the server, safe to print: no control characters."""
    return "".join(c for c in str(text) if c.isprintable())[:200]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the token somewhere else, so none is followed."""

    def redirect_request(self, *args, **kwargs):
        return None


def call(method: str, path: str, body: dict | None = None, *, auth: bool = True,
         timeout: float = WAIT) -> dict:
    url = server()
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" and parts.hostname not in ("127.0.0.1", "localhost"):
        raise BoardError("DEVQUEST_BOARD_URL must start with https://")
    headers = {"User-Agent": "devquest", "Content-Type": "application/json"}
    if auth:
        value = token()
        if not value:
            raise SignedOut("Leaderboards are off on this computer. Run: quest board on")
        headers["Authorization"] = f"Bearer {value}"
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=timeout) as response:
            found = json.load(response)
        if not isinstance(found, dict):
            raise ValueError("not an object")
        return found
    except urllib.error.HTTPError as error:
        try:
            message = clean(json.load(error)["error"])
        except (ValueError, KeyError, TypeError, OSError):
            message = f"The leaderboard answered {error.code}. Try again later."
        raise (SignedOut if error.code == 401 else BoardError)(message) from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        raise BoardError("Couldn't reach the leaderboard. Try again later.") from None


def kind(task_type: str, result: str, hints: int) -> str:
    if task_type == "leetcode":
        return "leetcode_hint" if hints else "leetcode"
    if task_type == "boss":
        return "boss_pass" if result == "pass" else "boss_done"
    return task_type if task_type in KINDS else "custom"  # a plan's own type


def payload(conn: sqlite3.Connection, user: str, today: date) -> list[dict]:
    """Exactly what an upload holds: recent attempts that earned XP.

    Ids are scrambled with the account number, because an imported attempt's id is made
    from its content. Without an account yet, they are left out.
    """
    rows = conn.execute(
        "SELECT id, day, task_type, result, hints FROM attempts "
        "WHERE base_xp > 0 AND day >= ? ORDER BY day, created_at, id",
        ((today - timedelta(days=DAYS_SENT)).isoformat(),))
    return [{
        "id": hashlib.sha256(f"{user}:{row['id']}".encode()).hexdigest()[:32] if user else "",
        "day": row["day"],
        "kind": kind(row["task_type"], row["result"], row["hints"]),
    } for row in rows]


def sync(today: date | None = None, *, force: bool = False, timeout: float = WAIT) -> None:
    """Upload if what would be sent has changed. Unforced, try at most every 10 minutes."""
    if not token():
        return
    now = datetime.now(UTC)
    with db.session() as conn:
        entries = payload(conn, db.get_meta(conn, "board_user"), today or date.today())
        mark = hashlib.sha256(json.dumps(entries).encode()).hexdigest()
        if mark == db.get_meta(conn, "board_sent"):
            return
        tried = db.get_meta(conn, "board_tried_at")
        if not force and tried and abs(now - datetime.fromisoformat(tried)) < RETRY:
            return
        db.set_meta(conn, "board_tried_at", now.isoformat())
    try:
        call("PUT", "/api/days", {"entries": entries}, timeout=timeout)
    except SignedOut:
        forget()
        raise
    with db.session() as conn:
        db.set_meta(conn, "board_sent", mark)


def _try_sync() -> None:
    try:
        sync(timeout=QUICK)
    except Exception:  # noqa: BLE001 - a leaderboard must never break a command
        pass


def quietly() -> None:
    """Upload in the background, waiting a few seconds at most and saying nothing."""
    if not token_file().exists():
        return
    worker = threading.Thread(target=_try_sync, daemon=True)  # bounds a slow name lookup too
    worker.start()
    worker.join(QUICK)


def after_command(args: list[str]) -> None:
    """Sync after a `quest` command, except the ones that run unattended and often."""
    if args[:1] in (["statusline"], ["hud"]) or args[:2] in (["leetcode", "mcp"],
                                                             ["nudge", "show"]):
        return
    quietly()


# --- Sign-in ------------------------------------------------------------------


def device_id(conn: sqlite3.Connection) -> str:
    """A random name for this computer."""
    found = db.get_meta(conn, "board_device")
    if not found:
        found = secrets.token_hex(16)
        db.set_meta(conn, "board_device", found)
    return found


def save_sign_in(found: dict) -> None:
    paths.write_private(token_file(), f"{server()}\n{found['token']}\n")
    with db.session() as conn:
        db.set_meta(conn, "board_user", str(found["user"]))
        db.set_meta(conn, "board_handle", clean(found["handle"]))
        db.set_meta(conn, "board_sent", "")
        db.set_meta(conn, "board_tried_at", "")


def forget() -> None:
    """Sign this computer out. The computer's random id is kept for next time."""
    token_file().unlink(missing_ok=True)
    with db.session() as conn:
        for key in ("board_user", "board_handle", "board_sent", "board_tried_at"):
            db.set_meta(conn, key, "")

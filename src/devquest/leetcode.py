"""Opt-in check of a LeetCode account's recent accepted submissions.

LeetCode has no official API for this and its terms forbid automated access, so
nothing here runs until the user has read WARNING and agreed. It reads only
public data, one request per check, and never logs in.
"""

import json
import os
import re
import sqlite3
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

from . import DevQuestError, db, paths
from .proof import Proof

URL = "https://leetcode.com/graphql"
RECENT = 20  # LeetCode shows no more than this
WARNING = (
    "LeetCode's terms of service forbid automated scraping and crawling, so your account "
    "could be restricted or banned. Be careful.\n"
    "If you agree, DevQuest reads your public list of recent accepted submissions when you "
    "log a LeetCode pass. It never asks for your password."
)
QUERY = """query recent($username: String!, $limit: Int!) {
  matchedUser(username: $username) { username }
  recentAcSubmissionList(username: $username, limit: $limit) { id titleSlug timestamp }
}"""


def fetch(username: str) -> list[dict]:
    """The account's recent accepted submissions, newest first."""
    body = json.dumps({"query": QUERY, "variables": {"username": username, "limit": RECENT}})
    request = urllib.request.Request(URL, data=body.encode(), headers={
        "Content-Type": "application/json", "Referer": "https://leetcode.com/",
        "User-Agent": "devquest"})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            data = json.load(response)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
        raise DevQuestError(f"Couldn't reach LeetCode ({error}). Try again later, or turn the "
                            "check off: quest leetcode disconnect") from None
    found = data.get("data") if isinstance(data, dict) else None
    if not found or not found.get("matchedUser"):
        raise DevQuestError(f"LeetCode returned no user '{username}'. Check the name, or turn "
                            "the check off: quest leetcode disconnect")
    return found.get("recentAcSubmissionList") or []


def username(conn: sqlite3.Connection) -> str:
    """The connected account, or empty. Kept on this machine only, never exported."""
    return db.get_meta(conn, "leetcode_user")


def connect(conn: sqlite3.Connection, name: str) -> None:
    """Save the account. The caller must have shown WARNING and got a yes."""
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,40}", name):
        raise DevQuestError("That doesn't look like a LeetCode username.")
    fetch(name)
    db.set_meta(conn, "leetcode_user", name)


def disconnect(conn: sqlite3.Connection) -> None:
    db.set_meta(conn, "leetcode_user", "")


SESSION_WARNING = (
    "Your LEETCODE_SESSION cookie is your logged-in account: whoever has it can act as you. "
    "DevQuest saves it in a plain text file in your data folder, never exports it, and gives "
    "it only to the LeetCode MCP server. LeetCode's terms forbid this kind of automated "
    "access, so your account could be restricted or banned."
)
SESSION_HELP = (
    "To copy it: sign in at leetcode.com, press F12, open Application (Firefox: Storage), "
    "then Cookies, then https://leetcode.com, and copy the value of LEETCODE_SESSION."
)


def session_file() -> Path:
    """A file rather than the database, so it can never end up in an export."""
    return paths.home() / "leetcode.session"


def session() -> str:
    try:
        return paths.read_text(session_file()).strip()
    except (OSError, UnicodeDecodeError):
        return ""


def clean_session(pasted: str) -> str:
    """Accept the bare value or `LEETCODE_SESSION=value;` as copied from a browser."""
    value = pasted.strip().removeprefix("LEETCODE_SESSION=").split(";")[0].strip().strip('"')
    if not re.fullmatch(r"[A-Za-z0-9._\-]{20,8000}", value):
        raise DevQuestError("That doesn't look like a LEETCODE_SESSION value.")
    return value


def save_session(value: str) -> None:
    target = session_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    # Created private on Linux. On Windows the user's own AppData folder protects it.
    handle = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        stream.write(value + "\n")


def remove_session() -> None:
    session_file().unlink(missing_ok=True)


def signed_in_as(value: str) -> str | None:
    """The username the cookie belongs to, "" if it isn't signed in, None if unreachable."""
    body = json.dumps({"query": "query { userStatus { isSignedIn username } }"})
    request = urllib.request.Request(URL, data=body.encode(), headers={
        "Content-Type": "application/json", "Referer": "https://leetcode.com/",
        "User-Agent": "devquest", "Cookie": f"LEETCODE_SESSION={value}"})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            status = json.load(response)["data"]["userStatus"]
        return status["username"] if status["isSignedIn"] else ""
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError, TypeError):
        return None


def slug(url: str) -> str:
    """The problem's name in a leetcode.com link, or empty for other sites."""
    match = re.match(r"https?://(?:www\.)?leetcode\.com/problems/([a-z0-9-]+)", url)
    return match.group(1) if match else ""


def verify(name: str, problem: str, since: date) -> Proof:
    """Proof that the account had `problem` accepted on or after `since`."""
    for item in fetch(name):
        if item.get("titleSlug") == problem and \
                date.fromtimestamp(int(item["timestamp"])) >= since:
            return Proof("leetcode", f"leetcode:{item['id']}",
                         f"{problem}, submission {item['id']}")
    raise DevQuestError(
        f"LeetCode shows no accepted '{problem}' for {name} since {since}. Submit it there, "
        f"then log it. Only the last {RECENT} accepted submissions can be seen.")

"""Opt-in check of a LeetCode account's recent accepted submissions.

LeetCode has no official API for this and its terms forbid automated access, so
nothing here runs until the user has read WARNING and agreed. It reads only
public data, one request per check, and never logs in.
"""

import json
import re
import sqlite3
import urllib.error
import urllib.request
from datetime import date

from . import DevQuestError, db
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

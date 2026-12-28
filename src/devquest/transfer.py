"""Move a plan and its progress between machines as JSON.

An export holds no XP. The importing side calculates it, so editing a file
can't invent points.
"""

import json
import sqlite3
import uuid
from datetime import date, datetime
from pathlib import Path

from . import DevQuestError, attempts, paths, rules, scheduling
from . import plan as plans

FORMAT = "devquest-export"
VERSION = 1

ATTEMPT_FIELDS = ("id", "day", "created_at", "task_type", "topic_id", "area", "item_id",
                  "difficulty", "result", "hints", "minutes", "score", "notes", "plan_sha",
                  "source")
TOPIC_FIELDS = ("id", "title", "area", "source", "created_on", "archived_on")
CHECK_FIELDS = ("id", "day", "kind", "status", "minutes", "postponed_to")


def _rows(conn: sqlite3.Connection, sql: str, *args) -> list[dict]:
    return [dict(row) for row in conn.execute(sql, args)]


def export_data(conn: sqlite3.Connection, now: datetime) -> dict:
    """Everything needed on another machine, plus a short summary for the chat skill."""
    today = now.date()
    loaded = plans.load_active(conn, today)
    found = []
    for row in _rows(conn, f"SELECT {', '.join(ATTEMPT_FIELDS)} FROM attempts "
                           "ORDER BY created_at, id"):
        proofs = _rows(conn, "SELECT kind, fingerprint, detail FROM proofs WHERE attempt_id = ?",
                       row["id"])
        row["proof"] = proofs[0] if proofs else None
        row["topics"] = _rows(
            conn, "SELECT topic_id, area, role FROM attempt_topics WHERE attempt_id = ?", row["id"])
        found.append(row)
    checks = _rows(conn, f"SELECT {', '.join(CHECK_FIELDS)} FROM checks ORDER BY day, id")
    for check in checks:
        check["scores"] = _rows(
            conn, "SELECT skill_id, score FROM check_scores WHERE check_id = ?", check["id"])
        check["answers"] = _rows(
            conn, "SELECT n, skill_id, question, answer FROM check_answers "
                  "WHERE check_id = ? ORDER BY n", check["id"])
    progress = attempts.progress(conn)
    return {
        "format": FORMAT,
        "version": VERSION,
        "exported_at": now.isoformat(timespec="seconds"),
        "summary": {
            "level": progress.level,
            "medal": progress.medal,
            "xp": progress.xp,
            "streak": attempts.streak(conn, today),
            "weak_topics": attempts.ranked_topics(conn),
            "due_reviews": attempts.due(conn, loaded[0], today) if loaded else [],
        },
        "plan_versions": _rows(
            conn, "SELECT toml, applied_at, effective_from FROM plan_versions ORDER BY id"),
        "topics": _rows(conn, f"SELECT {', '.join(TOPIC_FIELDS)} FROM topics ORDER BY rowid"),
        "daily_tasks": _rows(conn, "SELECT * FROM daily_tasks ORDER BY day, slot"),
        "attempts": found,
        "checks": checks,
    }


def read(path: Path) -> dict:
    try:
        data = json.loads(paths.read_text(path))
    except OSError as error:
        raise DevQuestError(f"Can't read {path}: {error.strerror}") from None
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise DevQuestError(f"{path} isn't a UTF-8 JSON file.") from None
    if not isinstance(data, dict):
        raise DevQuestError(f"{path} isn't a DevQuest file.")
    return data


def _checked_attempt(raw: dict) -> dict:
    row = {key: raw[key] for key in ATTEMPT_FIELDS}
    uuid.UUID(row["id"])
    date.fromisoformat(row["day"])
    datetime.fromisoformat(row["created_at"])
    if row["result"] not in attempts.RESULTS:
        raise ValueError("result")
    for key in ("hints", "minutes"):
        if not isinstance(row[key], int) or row[key] < 0:
            raise ValueError(key)
    if row["score"] is not None and not 0 <= row["score"] <= 5:
        raise ValueError("score")
    return row


def add_attempt(conn: sqlite3.Connection, plan: plans.Plan, row: dict, proof: dict | None,
                links: list[dict]) -> bool:
    """Insert one imported attempt, calculating its XP here. False if already saved."""
    if conn.execute("SELECT 1 FROM attempts WHERE id = ?", (row["id"],)).fetchone():
        return False
    task = plan.task(row["task_type"])
    if task is None:
        raise DevQuestError(f"The file has an unknown task type: '{row['task_type']}'")
    reused = proof is not None and conn.execute(
        "SELECT 1 FROM proofs WHERE fingerprint = ?", (proof["fingerprint"],)).fetchone()
    review_due = row["task_type"] == "review" and scheduling.is_due(
        attempts.events(conn, row["topic_id"], row["item_id"], before=row["created_at"]),
        date.fromisoformat(row["day"]), plan.intervals)
    has_proof = proof is not None and proof["kind"] in ("commit", "test", "file")
    base_xp = 0 if reused else rules.attempt_xp(
        row["task_type"], row["result"], row["hints"], proof_kind=task.proof, xp=task.xp,
        xp_hints=task.xp_hints, has_summary=bool(row["notes"].strip()), has_proof=has_proof,
        review_due=review_due)
    columns = [*ATTEMPT_FIELDS, "base_xp"]
    conn.execute(
        f"INSERT INTO attempts ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})",
        [*(row[key] for key in ATTEMPT_FIELDS), base_xp])
    if proof:
        conn.execute("INSERT INTO proofs VALUES (?, ?, ?, ?)",
                     (row["id"], proof["kind"], proof["fingerprint"], proof.get("detail", "")))
    for link in links:
        conn.execute("INSERT OR IGNORE INTO attempt_topics VALUES (?, ?, ?, ?)",
                     (row["id"], link["topic_id"], link.get("area", ""), link["role"]))
    return True


def import_data(conn: sqlite3.Connection, data: dict, today: date) -> int:
    """Merge an export into this database and return how many attempts were new."""
    if data.get("format") != FORMAT:
        raise DevQuestError("That isn't a DevQuest export.")
    if data.get("version") != VERSION:
        raise DevQuestError("That export is from a different DevQuest version.")
    try:
        for version in data["plan_versions"]:
            plans.parse(version["toml"])
            datetime.fromisoformat(version["applied_at"])
            date.fromisoformat(version["effective_from"])
            key = (plans.sha(version["toml"]), version["applied_at"])
            if not conn.execute("SELECT 1 FROM plan_versions WHERE sha = ? AND applied_at = ?",
                                key).fetchone():
                conn.execute(
                    "INSERT INTO plan_versions (sha, toml, applied_at, effective_from) "
                    "VALUES (?, ?, ?, ?)",
                    (key[0], version["toml"], key[1], version["effective_from"]))
        newest = plans.latest(conn)
        if newest is None:
            raise DevQuestError("The export has no plan.")
        fallback = plans.parse(newest["toml"])
        for topic in data["topics"]:
            conn.execute(
                f"INSERT OR IGNORE INTO topics ({', '.join(TOPIC_FIELDS)}) VALUES "
                "(?, ?, ?, ?, ?, ?)", [topic[key] for key in TOPIC_FIELDS])
        rows = sorted(data["attempts"], key=lambda a: (a["created_at"], a["id"]))
        added = 0
        for raw in rows:
            row = _checked_attempt(raw)
            plan = plans.by_sha(conn, row["plan_sha"]) or fallback
            added += add_attempt(conn, plan, row, raw.get("proof"), raw.get("topics", []))
        for slot in data.get("daily_tasks", []):
            conn.execute(
                "INSERT OR IGNORE INTO daily_tasks (day, slot, task_type, topic_id, item_id, "
                "attempt_id) VALUES (?, ?, ?, ?, ?, ?)",
                [slot[k] for k in ("day", "slot", "task_type", "topic_id", "item_id",
                                   "attempt_id")])
        for check in data.get("checks", []):
            _add_check(conn, check)
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise DevQuestError(f"The file is damaged or incomplete ({error}).") from None

    # Bring topics and plan.toml in line with the plan now in force.
    conn.execute("DELETE FROM meta WHERE key = 'topics_sha'")
    plans.load_active(conn, today)
    newest_text = plans.latest(conn)["toml"]
    target = paths.plan_file()
    if target.exists() and paths.read_text(target) != newest_text:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        paths.write_text(paths.backups() / f"plan-{stamp}.toml", paths.read_text(target))
    paths.write_text(target, newest_text)
    return added


def _add_check(conn: sqlite3.Connection, check: dict) -> None:
    """Keep a saved check unless this copy is further along."""
    old = conn.execute("SELECT status FROM checks WHERE id = ?", (check["id"],)).fetchone()
    if old and (old["status"] == "done" or check["status"] != "done"):
        return
    conn.execute(
        f"INSERT OR REPLACE INTO checks ({', '.join(CHECK_FIELDS)}) VALUES (?, ?, ?, ?, ?, ?)",
        [check[key] for key in CHECK_FIELDS])
    for score in check.get("scores", []):
        conn.execute("INSERT OR REPLACE INTO check_scores VALUES (?, ?, ?)",
                     (check["id"], score["skill_id"], score["score"]))
    for answer in check.get("answers", []):
        conn.execute("INSERT OR REPLACE INTO check_answers VALUES (?, ?, ?, ?, ?)",
                     (check["id"], answer["n"], answer["skill_id"], answer["question"],
                      answer["answer"]))

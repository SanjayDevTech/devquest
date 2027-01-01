"""Move a plan and its progress between machines as JSON.

An export holds no XP. The importing side calculates it, so editing a file
can't invent points.
"""

import json
import re
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

from . import DevQuestError, attempts, checks, db, notes, paths, proof, rules, scheduling
from . import plan as plans

FORMAT = "devquest-export"
RESULTS_FORMAT = "devquest-results"
VERSION = 1

ATTEMPT_FIELDS = ("id", "day", "created_at", "task_type", "topic_id", "area", "item_id",
                  "difficulty", "result", "hints", "minutes", "score", "notes", "plan_sha",
                  "source")
TOPIC_FIELDS = ("id", "title", "area", "source", "created_on", "archived_on")
CHECK_FIELDS = ("id", "day", "kind", "status", "minutes", "postponed_to")
SETTINGS = ("problem_list", "own_set", "links_read")  # the player's learning choices
STUDY_FILE = re.compile(r"[a-z0-9][a-z0-9-]{0,200}\.md")  # a name only, never a path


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
    saved_checks = _rows(
        conn, f"SELECT {', '.join(CHECK_FIELDS)} FROM checks ORDER BY day, id")
    for check in saved_checks:
        check["scores"] = _rows(
            conn, "SELECT skill_id, score FROM check_scores WHERE check_id = ?", check["id"])
        check["answers"] = _rows(
            conn, "SELECT n, skill_id, question, answer FROM check_answers "
                  "WHERE check_id = ? ORDER BY n", check["id"])
    progress = attempts.progress(conn)
    return {
        "notes": notes.everything(),
        "settings": {key: value for key in SETTINGS if (value := db.get_meta(conn, key))},
        "study": {file.name: paths.read_text(file)
                  for file in sorted((paths.home() / "study").glob("*.md"))},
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
            "boss": attempts.boss_info(conn, loaded[0], today) if loaded else None,
            "next_check": str(checks.next_due(conn, today) or ""),
        },
        "plan_versions": _rows(
            conn, "SELECT toml, applied_at, effective_from FROM plan_versions ORDER BY id"),
        "topics": _rows(conn, f"SELECT {', '.join(TOPIC_FIELDS)} FROM topics ORDER BY rowid"),
        "daily_tasks": _rows(conn, "SELECT * FROM daily_tasks ORDER BY day, slot"),
        "attempts": found,
        "checks": saved_checks,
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
    known = conn.execute("SELECT 1 FROM attempts WHERE id = ?", (row["id"],)).fetchone()
    if known:
        # Proof added on the other machine since the last import still counts.
        if proof is None or conn.execute(
                "SELECT 1 FROM proofs WHERE attempt_id = ?", (row["id"],)).fetchone():
            return False
    task = plan.task(row["task_type"])
    if task is None:
        raise DevQuestError(f"The file has an unknown task type: '{row['task_type']}'")
    reused = proof is not None and conn.execute(
        "SELECT 1 FROM proofs WHERE fingerprint = ?", (proof["fingerprint"],)).fetchone()
    review_due = row["task_type"] == "review" and scheduling.is_due(
        attempts.events(conn, row["topic_id"], row["item_id"], before=row["created_at"]),
        date.fromisoformat(row["day"]), plan.intervals)
    has_proof = proof is not None and proof["kind"] in ("commit", "test", "file", "leetcode")
    base_xp = 0 if reused else rules.attempt_xp(
        row["task_type"], row["result"], row["hints"], proof_kind=task.proof, xp=task.xp,
        xp_hints=task.xp_hints, has_summary=bool(row["notes"].strip()), has_proof=has_proof,
        review_due=review_due)
    if row["task_type"] == "boss":
        base_xp = max(0, base_xp - attempts.boss_xp_on(conn, row["day"], row["id"]))
    if known:
        conn.execute("INSERT INTO proofs VALUES (?, ?, ?, ?)",
                     (row["id"], proof["kind"], proof["fingerprint"], proof.get("detail", "")))
        conn.execute("UPDATE attempts SET base_xp = max(base_xp, ?) WHERE id = ?",
                     (base_xp, row["id"]))
        return False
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
        for saved in data.get("checks", []):
            _add_check(conn, saved)
        for topic_id, text in data.get("notes", {}).items():
            notes.merge(topic_id, text)
        _add_learning(conn, data.get("settings", {}), data.get("study", {}))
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


def _add_learning(conn: sqlite3.Connection, settings: dict, study: dict) -> None:
    """Choices and study lists from the other machine. What is already here stays."""
    for key in ("problem_list", "own_set"):
        if settings.get(key) and not db.get_meta(conn, key):
            db.set_meta(conn, key, str(settings[key]))
    read_links = set(json.loads(settings.get("links_read") or "[]"))
    if read_links:
        read_links |= set(json.loads(db.get_meta(conn, "links_read", "[]")))
        db.set_meta(conn, "links_read", json.dumps(sorted(read_links)))
    for name, text in study.items():
        file = paths.home() / "study" / name
        if STUDY_FILE.fullmatch(name) and not file.exists():
            paths.write_text(file, text)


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


# --- Results from the Claude chat skill --------------------------------------


@dataclass
class Imported:
    added: int
    need_proof: list[tuple[str, str]]  # (attempt id, what it was)
    notes: int = 0


def _content_id(*parts: object) -> str:
    """An id made from the content, so the same file never counts twice.

    Ids written by a chat model aren't reliably random, so they aren't used.
    """
    text = json.dumps(parts, sort_keys=True, ensure_ascii=False)
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"devquest:{text}"))


def _number(value: object, name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 24 * 60:
        raise DevQuestError(f"'{name}' must be a whole number, not negative.")
    return value


def import_results(conn: sqlite3.Connection, data: dict, now: datetime) -> Imported:
    """Save the attempts from a chat session. Any XP written in the file is ignored."""
    if data.get("version") != VERSION:
        raise DevQuestError("That results file is from a different DevQuest version.")
    today = now.date()
    loaded = plans.load_active(conn, today)
    if loaded is None:
        raise DevQuestError("Import your plan first: quest plan apply FILE, or quest init.")
    plan, plan_sha = loaded
    result = Imported(0, [])
    try:
        for topic in data.get("topics", []):
            if not plans.SLUG.match(topic["id"]) or not topic["title"].strip() \
                    or not topic["area"].strip():
                raise DevQuestError(f"Bad topic in the file: {topic.get('id')}")
            conn.execute(
                "INSERT OR IGNORE INTO topics (id, title, area, source, created_on) "
                "VALUES (?, ?, ?, 'user', ?)",
                (topic["id"], topic["title"].strip(), topic["area"].strip(), today.isoformat()))
        for order, raw in enumerate(data.get("attempts", [])):
            _import_chat_attempt(conn, plan, plan_sha, raw, order, now, result)
        for check in data.get("checks", []):
            _import_chat_check(conn, check, today)
        for raw in data.get("topic_notes", []):
            row = attempts.topic(conn, raw["topic"])
            day, text = date.fromisoformat(raw["date"]), raw["text"].strip()
            if day > today or not text:
                raise DevQuestError(f"A note is empty or dated in the future: {row['id']}")
            result.notes += notes.merge(row["id"], f"# {row['title']}\n\n## {day}\n{text}\n")
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise DevQuestError(f"The file is damaged or incomplete ({error}).") from None
    db.set_meta(conn, "peak_level", str(attempts.progress(conn).level))
    return result


def _import_chat_attempt(conn, plan, plan_sha, raw, order, now, result: Imported) -> None:
    day = date.fromisoformat(raw["date"])
    if day > now.date():
        raise DevQuestError(f"An attempt is dated in the future: {day}")
    covered, gaps = list(raw.get("covered", [])), list(raw.get("gaps", []))
    entry = attempts.Entry(
        task_type=raw["type"], result=raw["result"], topic=raw.get("topic", ""),
        item=raw.get("item", ""), difficulty=raw.get("difficulty", ""),
        hints=_number(raw.get("hints", 0), "hints"),
        minutes=_number(raw.get("minutes", 0), "minutes"), score=raw.get("score"),
        notes=raw.get("notes", "").strip(), covered=covered, gaps=gaps)
    attempts.check_entry(conn, plan, entry)
    moment = min(datetime.combine(day, time(12)).astimezone(), now)
    row = {
        "id": _content_id(raw["date"], entry.task_type, entry.topic, entry.item, entry.result,
                          entry.hints, entry.minutes, entry.notes, covered, gaps),
        "day": day.isoformat(),
        "created_at": (moment.astimezone(UTC) + timedelta(microseconds=order)).isoformat(),
        "task_type": entry.task_type, "topic_id": entry.topic,
        "area": attempts.topic(conn, entry.topic)["area"] if entry.topic else "",
        "item_id": entry.item, "difficulty": entry.difficulty, "result": entry.result,
        "hints": entry.hints, "minutes": entry.minutes, "score": entry.score,
        "notes": entry.notes, "plan_sha": plan_sha, "source": "chat",
    }
    task = plan.task(entry.task_type)
    saved = None
    if task.proof == "summary" and entry.notes:
        found = proof.summary(entry.task_type, entry.topic, entry.item, entry.notes, row["day"])
        saved = {"kind": found.kind, "fingerprint": found.fingerprint}
    links = [{"topic_id": i, "area": attempts.topic(conn, i)["area"], "role": role}
             for role, ids in (("covered", covered), ("gap", gaps)) for i in dict.fromkeys(ids)]
    if add_attempt(conn, plan, row, saved, links):
        result.added += 1
        if task.proof in rules.CODE_PROOFS and entry.result == "pass":
            what = " ".join(p for p in (entry.task_type, entry.topic, entry.item) if p)
            result.need_proof.append((row["id"], f"{what}, {row['day']}"))


def _import_chat_check(conn, check: dict, today: date) -> None:
    day = date.fromisoformat(check["date"])
    if day > today:
        raise DevQuestError(f"A progress check is dated in the future: {day}")
    check_id = _content_id("check", check["date"], check["scores"], check["answers"])
    if not conn.execute("SELECT 1 FROM checks WHERE id = ?", (check_id,)).fetchone():
        checks.save(conn, check, day, check_id=check_id)

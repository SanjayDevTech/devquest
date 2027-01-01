"""Progress checks: when the next one is due, saving them and reading history.

Check scores are kept apart from attempts, so they never touch XP or streaks.
"""

import sqlite3
import uuid
from datetime import date, timedelta

from . import DevQuestError, attempts, report

WEEK_AFTER, THEN_EVERY = 7, 30
POSTPONE_DAYS = 2


def _closed(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Checks that used up a slot: done or skipped, oldest first."""
    return conn.execute(
        "SELECT * FROM checks WHERE status IN ('done', 'skipped') ORDER BY day, rowid").fetchall()


def next_due(conn: sqlite3.Connection, today: date) -> date | None:
    """The day the next check is due, or None before there is a plan.

    The baseline is due right after setup, the next 7 days later, then every 30.
    """
    setup = conn.execute("SELECT MIN(effective_from) FROM plan_versions").fetchone()[0]
    if setup is None:
        return None
    closed = _closed(conn)
    if not closed:
        due = date.fromisoformat(setup)
    else:
        gap = WEEK_AFTER if len(closed) == 1 else THEN_EVERY
        due = date.fromisoformat(closed[-1]["day"]) + timedelta(days=gap)
    later = conn.execute(
        "SELECT MAX(postponed_to) FROM checks WHERE status = 'postponed' AND day >= ?",
        (closed[-1]["day"] if closed else "",)).fetchone()[0]
    return max(due, date.fromisoformat(later)) if later else due


def kind(conn: sqlite3.Connection) -> str:
    done = conn.execute("SELECT COUNT(*) FROM checks WHERE status = 'done'").fetchone()[0]
    return ("baseline", "week", "monthly")[min(done, 2)]


def _add(conn: sqlite3.Connection, day: date, status: str, minutes: int = 0,
         postponed_to: date | None = None, check_id: str = "") -> str:
    check_kind = kind(conn)
    conn.execute("DELETE FROM checks WHERE status = 'postponed'")
    check_id = check_id or str(uuid.uuid4())
    conn.execute(
        "INSERT INTO checks (id, day, kind, status, minutes, postponed_to) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (check_id, day.isoformat(), check_kind, status, minutes,
         postponed_to.isoformat() if postponed_to else None))
    return check_id


def save(conn: sqlite3.Connection, data: object, today: date, check_id: str = "") -> str:
    """Save a finished check: minutes, a 0-5 score per skill and the full answers."""
    if not isinstance(data, dict):
        raise DevQuestError("The check file must hold minutes, scores and answers.")
    minutes, scores, answers = data.get("minutes"), data.get("scores"), data.get("answers")
    if not isinstance(minutes, int) or not 0 <= minutes <= 24 * 60:
        raise DevQuestError("'minutes' must be a whole number.")
    if not isinstance(scores, dict) or not scores or not all(
            isinstance(v, int | float) and not isinstance(v, bool) and 0 <= v <= 5
            for v in scores.values()):
        raise DevQuestError("'scores' must give each skill a score from 0 to 5.")
    if not isinstance(answers, list) or not answers or not all(
            isinstance(a, dict) and a.get("skill") in scores
            and isinstance(a.get("question"), str) and a["question"].strip()
            and isinstance(a.get("answer"), str) for a in answers):
        raise DevQuestError("'answers' must list a skill (one with a score), question and "
                            "answer for every question.")
    if {a["skill"] for a in answers} != set(scores):
        raise DevQuestError("Every scored skill needs at least one answer.")
    # "backend" and "Backend" are one skill: keep the spelling used first, so checks compare.
    known: dict[str, str] = {}
    for row in conn.execute("SELECT s.skill_id FROM check_scores s JOIN checks c "
                            "ON c.id = s.check_id ORDER BY c.day, c.rowid"):
        known.setdefault(row["skill_id"].casefold(), row["skill_id"])
    names = {skill: known.get(skill.casefold(), skill) for skill in scores}
    if len(set(names.values())) != len(names):
        raise DevQuestError("Two scores are for the same skill, written differently.")
    scores = {names[skill]: value for skill, value in scores.items()}
    answers = [{**a, "skill": names[a["skill"]]} for a in answers]
    check_id = _add(conn, today, "done", minutes, check_id=check_id)
    conn.executemany("INSERT INTO check_scores VALUES (?, ?, ?)",
                     [(check_id, skill, score) for skill, score in scores.items()])
    conn.executemany(
        "INSERT INTO check_answers VALUES (?, ?, ?, ?, ?)",
        [(check_id, n, a["skill"], a["question"], a["answer"])
         for n, a in enumerate(answers, 1)])
    return check_id


def skip(conn: sqlite3.Connection, today: date) -> None:
    _add(conn, today, "skipped")


def postpone(conn: sqlite3.Connection, today: date, days: int = POSTPONE_DAYS) -> date:
    if not 1 <= days <= 90:
        raise DevQuestError("Postpone by 1 to 90 days.")
    current = next_due(conn, today) or today
    until = max(current, today) + timedelta(days=days)
    _add(conn, today, "postponed", postponed_to=until)
    return until


def done_checks(conn: sqlite3.Connection) -> list[report.Check]:
    found = []
    for row in conn.execute("SELECT * FROM checks WHERE status = 'done' ORDER BY day, rowid"):
        scores = {
            s["skill_id"]: s["score"] for s in conn.execute(
                "SELECT * FROM check_scores WHERE check_id = ? ORDER BY rowid", (row["id"],))
        }
        found.append(report.Check(date.fromisoformat(row["day"]), scores, row["minutes"]))
    return found


def questions(conn: sqlite3.Connection) -> list[dict]:
    """Questions already asked, so the next check can use new ones."""
    return [
        {"skill": r["skill_id"], "question": r["question"], "day": r["day"]}
        for r in conn.execute(
            "SELECT a.skill_id, a.question, c.day FROM check_answers a "
            "JOIN checks c ON c.id = a.check_id ORDER BY c.day, c.rowid, a.n")
    ]


def history(conn: sqlite3.Connection) -> list[report.Attempt]:
    """Every attempt, oldest first, in the shape the calculations use."""
    links: dict[tuple[str, str], list[str]] = {}
    for row in conn.execute("SELECT * FROM attempt_topics ORDER BY rowid"):
        links.setdefault((row["attempt_id"], row["role"]), []).append(row["topic_id"])
    return [
        report.Attempt(
            date.fromisoformat(r["day"]), r["task_type"], r["result"], r["topic_id"],
            r["item_id"], r["area"], r["difficulty"], r["hints"], r["minutes"], r["score"],
            tuple(links.get((r["id"], "covered"), ())), tuple(links.get((r["id"], "gap"), ())))
        for r in conn.execute("SELECT * FROM attempts ORDER BY created_at, id")
    ]


def build_report(conn: sqlite3.Connection, period: str, today: date) -> dict:
    titles = {t["id"]: t["title"] for t in attempts.topics(conn, include_archived=True)}
    return report.build(period, today, history(conn), done_checks(conn),
                        attempts.streak(conn, today), titles)

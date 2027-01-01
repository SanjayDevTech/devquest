"""Save attempts, and work out totals, reviews and topic strength from them."""

import sqlite3
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from . import DevQuestError, db, leetcode, proof, rules, scheduling
from .plan import Plan

RESULTS = ("pass", "partial", "miss")
RESULT_VALUE = {"pass": 1.0, "partial": 0.5, "miss": 0.0}
NEEDS_TOPIC = ("leetcode", "concept", "duel", "review", "learned")


@dataclass
class Entry:
    task_type: str
    result: str
    topic: str = ""
    item: str = ""
    difficulty: str = ""
    hints: int = 0
    minutes: int = 0
    score: float | None = None
    notes: str = ""
    covered: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    commit_hash: str | None = None
    repo: str | None = None
    test: str | None = None
    test_dir: str | None = None
    file: str | None = None


@dataclass
class Recorded:
    id: str
    xp: int
    before: rules.Progress
    after: rules.Progress
    streak_before: int
    streak_after: int
    first_today: bool
    days_away: int


# --- Reading history ---------------------------------------------------------


def earned(conn: sqlite3.Connection, without: str = "") -> list[rules.Earned]:
    """What each attempt earned, oldest first. `without` leaves one attempt out."""
    return [
        rules.Earned(date.fromisoformat(r["day"]), r["task_type"], r["result"], r["base_xp"])
        for r in conn.execute(
            "SELECT day, task_type, result, base_xp FROM attempts WHERE id != ? "
            "ORDER BY created_at, id", (without,))
    ]


def progress(conn: sqlite3.Connection) -> rules.Progress:
    result = rules.progress(earned(conn))
    # The highest level reached is kept, so it never drops.
    peak = int(db.get_meta(conn, "peak_level", "1"))
    if peak > result.level:
        result = rules.Progress(result.xp, peak, result.xp_by_day, result.waiting_gate)
    return result


def streak(conn: sqlite3.Connection, today: date) -> int:
    days = [day for day, xp in progress(conn).xp_by_day.items() if xp > 0]
    return scheduling.streak(days, today)


def events(conn: sqlite3.Connection, topic: str, item: str,
           before: str = "9999") -> list[tuple[date, str]]:
    """Review history for one item. A boss gap counts as a miss on its topic."""
    rows = conn.execute(
        "SELECT day, result, created_at, id FROM attempts "
        "WHERE topic_id = ? AND item_id = ? AND created_at < ?", (topic, item, before)).fetchall()
    found = [(r["created_at"], r["id"], r["day"], r["result"]) for r in rows]
    if not item:
        found += [
            (r["created_at"], r["id"], r["day"], "miss")
            for r in conn.execute(
                "SELECT a.created_at, a.id, a.day FROM attempt_topics t "
                "JOIN attempts a ON a.id = t.attempt_id "
                "WHERE t.topic_id = ? AND t.role = 'gap' AND a.created_at < ?", (topic, before))
        ]
    return [(date.fromisoformat(day), result) for _, _, day, result in sorted(found)]


def topics(conn: sqlite3.Connection, include_archived: bool = False) -> list[sqlite3.Row]:
    where = "" if include_archived else "WHERE archived_on IS NULL"
    return conn.execute(f"SELECT * FROM topics {where} ORDER BY rowid").fetchall()


def topic(conn: sqlite3.Connection, topic_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM topics WHERE id = ?", (topic_id,)).fetchone()
    if row is None:
        raise DevQuestError(
            f"Unknown topic '{topic_id}'. See: quest topic list, or add it: quest topic add")
    return row


# Solve this many problems of a pattern and its name is no longer given away.
HIDE_PATTERN_AFTER = 3
CONFIRM_DAYS = 2  # a second pass this much later confirms the first


def solved_in_topic(conn: sqlite3.Connection, topic_id: str) -> int:
    """How many different problems of a topic have been passed."""
    return conn.execute(
        "SELECT COUNT(DISTINCT item_id) FROM attempts "
        "WHERE topic_id = ? AND item_id != '' AND result = 'pass'", (topic_id,)).fetchone()[0]


def confirmed(results: list[tuple[str, str]]) -> bool:
    """Passed again days after a first pass, with no miss since that first one."""
    passes: list[date] = []
    for day, result in results:
        if result == "miss":
            passes = []
        elif result == "pass":
            passes.append(date.fromisoformat(day))
    return bool(passes) and (passes[-1] - passes[0]).days >= CONFIRM_DAYS


def standing(conn: sqlite3.Connection) -> tuple[int, int]:
    """Topics passed for good, and topics whose pass is still provisional."""
    results = topic_results(conn)
    found = [results.get(row["id"], []) for row in topics(conn)]
    passed = [r for r in found if any(result == "pass" for _, result in r)]
    sure = sum(map(confirmed, passed))
    return sure, len(passed) - sure


def due(conn: sqlite3.Connection, plan: Plan, today: date) -> list[dict]:
    """Items whose review date has arrived, most overdue first."""
    active = {row["id"]: row for row in topics(conn)}
    keys = conn.execute(
        "SELECT topic_id, item_id FROM attempts WHERE topic_id != '' "
        "UNION SELECT topic_id, '' FROM attempt_topics WHERE role = 'gap'").fetchall()
    found = []
    for key in keys:
        row = active.get(key["topic_id"])
        if row is None:
            continue
        state = scheduling.review_state(events(conn, row["id"], key["item_id"]), plan.intervals)
        if state and state.due <= today:
            planned = plan.topic(row["id"])
            problem = next((p for p in planned.problems if p.id == key["item_id"]), None) \
                if planned else None
            found.append({
                "topic": row["id"], "title": row["title"], "area": row["area"],
                "item": key["item_id"], "item_title": problem.title if problem else "",
                "url": problem.url if problem else "", "due": state.due.isoformat(),
                "pattern_hidden": bool(key["item_id"])
                and solved_in_topic(conn, row["id"]) >= HIDE_PATTERN_AFTER,
                # Every second review of a problem is solving it again.
                "resolve": bool(problem and problem.url) and conn.execute(
                    "SELECT COUNT(*) FROM attempts WHERE topic_id = ? AND item_id = ? "
                    "AND task_type = 'review'", (row["id"], key["item_id"])).fetchone()[0] % 2 == 1,
            })
    return sorted(found, key=lambda d: (d["due"], d["topic"], d["item"]))


def topic_results(conn: sqlite3.Connection) -> dict[str, list[tuple[str, str]]]:
    """`(day, result)` per topic, oldest first, counting boss gaps as misses."""
    rows = conn.execute(
        "SELECT topic_id AS topic, day, result, created_at FROM attempts WHERE topic_id != '' "
        "UNION ALL SELECT t.topic_id, a.day, 'miss', a.created_at FROM attempt_topics t "
        "JOIN attempts a ON a.id = t.attempt_id WHERE t.role = 'gap' ORDER BY created_at")
    found: dict[str, list[tuple[str, str]]] = {}
    for row in rows:
        found.setdefault(row["topic"], []).append((row["day"], row["result"]))
    return found


def strength(results: list[tuple[str, str]]) -> float:
    """0 to 1 from the last five results. An untouched topic counts as middling.

    Until a pass is confirmed days later, a topic can't count as strong.
    """
    recent = results[-5:]
    if not recent:
        return 0.5
    value = sum(RESULT_VALUE[r] for _, r in recent) / len(recent)
    return value if confirmed(results) else min(value, 0.7)


def ranked_topics(conn: sqlite3.Connection, strongest: bool = False, limit: int = 5) -> list[dict]:
    results = topic_results(conn)
    scored = [
        {"topic": row["id"], "title": row["title"],
         "strength": round(strength(results[row["id"]]), 2)}
        for row in topics(conn) if row["id"] in results
    ]
    scored = [s for s in scored if (s["strength"] >= 0.8 if strongest else s["strength"] < 0.8)]
    return sorted(scored, key=lambda s: -s["strength"] if strongest else s["strength"])[:limit]


def journey(conn: sqlite3.Connection) -> dict:
    """The whole story, shown at level 50."""
    active_days = sum(1 for xp in progress(conn).xp_by_day.values() if xp > 0)
    problems = conn.execute(
        "SELECT COUNT(DISTINCT topic_id || '/' || item_id) FROM attempts "
        "WHERE task_type IN ('leetcode', 'review') AND result = 'pass' AND item_id != ''"
    ).fetchone()[0]
    bosses = conn.execute(
        "SELECT COUNT(*) FROM attempts WHERE task_type = 'boss' AND result = 'pass'").fetchone()[0]
    return {"days_active": active_days, "problems_solved": problems, "bosses_passed": bosses,
            "strongest_topics": [t["title"] for t in ranked_topics(conn, strongest=True)]}


def boss_info(conn: sqlite3.Connection, plan: Plan, today: date) -> dict:
    """Whether a boss is due, how hard it should be and which topics to draw from."""
    row = conn.execute(
        "SELECT MAX(day) AS day FROM attempts WHERE task_type = 'boss'").fetchone()
    first = conn.execute("SELECT MIN(day) AS day FROM attempts").fetchone()
    since = row["day"] or first["day"]
    due = bool(since) and (today - date.fromisoformat(since)).days >= plan.boss_every_days
    current = progress(conn)
    recent = [r["topic_id"] for r in conn.execute(
        "SELECT topic_id, MAX(created_at) AS at FROM attempts WHERE topic_id != '' "
        "GROUP BY topic_id ORDER BY at DESC LIMIT 5")]
    return {
        "due": due or current.waiting_gate is not None,
        "difficulty_medal": current.medal,
        "final_boss": current.level == rules.MAX_LEVEL - 1,
        "waiting_for_level": current.waiting_gate,
        "weak_topics": [t["topic"] for t in ranked_topics(conn)],
        "recent_topics": recent,
    }


# --- Saving ------------------------------------------------------------------


def account_problem(conn: sqlite3.Connection, plan: Plan, task_type: str, topic_id: str,
                    item: str) -> tuple[str, str]:
    """`(account, problem)` when a pass must be checked on LeetCode, else empty strings."""
    name = leetcode.username(conn)
    if not name or task_type != "leetcode":
        return "", ""
    if not item:
        raise DevQuestError("Your LeetCode account is connected, so a pass needs --item.")
    planned = plan.topic(topic_id)
    problem = next((p for p in planned.problems if p.id == item), None) if planned else None
    # A problem on another site keeps the usual proof.
    found = leetcode.slug(problem.url) if problem else item
    return (name, found) if found else ("", "")


def check_entry(conn: sqlite3.Connection, plan: Plan, entry: Entry) -> None:
    if plan.task(entry.task_type) is None:
        known = sorted({t.id for t in plan.tasks} | set(rules.DEFAULT_XP) | {"boss"})
        raise DevQuestError(f"Unknown task type '{entry.task_type}'. Use one of: "
                            f"{', '.join(known)}")
    if entry.result not in RESULTS:
        raise DevQuestError("The result must be pass, partial or miss.")
    if entry.hints < 0 or entry.minutes < 0 or entry.minutes > 24 * 60:
        raise DevQuestError("Hints and minutes can't be negative, and minutes can't pass a day.")
    if entry.score is not None and not 0 <= entry.score <= 5:
        raise DevQuestError("The score is from 0 to 5.")
    if entry.difficulty not in ("", "easy", "medium", "hard"):
        raise DevQuestError("Difficulty is easy, medium or hard.")
    if entry.task_type == "boss":
        if entry.topic:
            raise DevQuestError("A boss takes its topics with --covered, not --topic.")
        if len(set(entry.covered)) < 2 or entry.score is None:
            raise DevQuestError("A boss needs --covered at least twice (two topics) and --score.")
        if len(set(entry.gaps)) > 3:
            raise DevQuestError("Name at most the three biggest gaps with --gap.")
        if entry.result == "pass" and progress(conn).level == rules.MAX_LEVEL - 1:
            areas = {t["area"] for t in topics(conn)}
            missing = areas - {topic(conn, i)["area"] for i in entry.covered}
            if missing:
                raise DevQuestError("The level 50 boss covers the whole plan. Add a --covered "
                                    f"topic from: {', '.join(sorted(missing))}")
    elif entry.covered or entry.gaps:
        raise DevQuestError("--covered and --gap are only for a boss.")
    if entry.task_type in NEEDS_TOPIC and not entry.topic:
        raise DevQuestError(f"A {entry.task_type} attempt needs --topic.")
    for topic_id in [entry.topic, *entry.covered, *entry.gaps]:
        if topic_id:
            topic(conn, topic_id)


def boss_xp_on(conn: sqlite3.Connection, day: str, skip_id: str = "") -> int:
    """Boss XP already given for a day."""
    return conn.execute(
        "SELECT COALESCE(SUM(base_xp), 0) FROM attempts "
        "WHERE task_type = 'boss' AND day = ? AND id != ?", (day, skip_id)).fetchone()[0]


def record(conn: sqlite3.Connection, plan: Plan, plan_sha: str, entry: Entry,
           now: datetime) -> Recorded:
    """Check an attempt and its proof, then save it. Raises without saving anything."""
    check_entry(conn, plan, entry)
    today = now.date()
    day = today.isoformat()
    created_at = now.astimezone(UTC).isoformat()
    task = plan.task(entry.task_type)
    notes = entry.notes.strip()

    area, difficulty = "", entry.difficulty
    if entry.topic:
        area = topic(conn, entry.topic)["area"]
        planned = plan.topic(entry.topic)
        for problem in planned.problems if planned else ():
            if problem.id == entry.item:
                difficulty = problem.difficulty

    found: proof.Proof | None = None
    if task.proof in rules.CODE_PROOFS:
        if entry.result == "pass":
            name, slug = account_problem(conn, plan, entry.task_type, entry.topic, entry.item)
            found = leetcode.verify(name, slug, today) if name else proof.check(
                task.proof, commit_hash=entry.commit_hash, repo=entry.repo, test=entry.test,
                test_dir=entry.test_dir, file=entry.file, since=today)
    else:
        if not notes:
            raise DevQuestError(f"A {entry.task_type} attempt needs a summary: "
                                "--notes or --notes-file.")
        found = proof.summary(entry.task_type, entry.topic, entry.item, notes, day)
    if found:
        used = conn.execute(
            "SELECT a.day FROM proofs p JOIN attempts a ON a.id = p.attempt_id "
            "WHERE p.fingerprint = ?", (found.fingerprint,)).fetchone()
        if used:
            raise DevQuestError(f"That proof was already used on {used['day']}. "
                                "The same proof can't earn XP twice.")

    review_due = entry.task_type == "review" and scheduling.is_due(
        events(conn, entry.topic, entry.item), today, plan.intervals)
    base_xp = rules.attempt_xp(
        entry.task_type, entry.result, entry.hints, proof_kind=task.proof, xp=task.xp,
        xp_hints=task.xp_hints, has_summary=bool(notes), has_proof=found is not None,
        review_due=review_due)
    if entry.task_type == "boss":  # one a day: a better one adds only the difference
        base_xp = max(0, base_xp - boss_xp_on(conn, day))

    before = progress(conn)
    streak_before = streak(conn, today)
    active = [d for d, xp in before.xp_by_day.items() if xp > 0]
    first_today = today not in active
    days_away = (today - max(active)).days if active else 0

    attempt_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO attempts (id, day, created_at, task_type, topic_id, area, item_id, "
        "difficulty, result, hints, minutes, score, notes, base_xp, plan_sha, source) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'cli')",
        (attempt_id, day, created_at, entry.task_type, entry.topic, area, entry.item, difficulty,
         entry.result, entry.hints, entry.minutes, entry.score, notes, base_xp, plan_sha))
    if found:
        conn.execute("INSERT INTO proofs VALUES (?, ?, ?, ?)",
                     (attempt_id, found.kind, found.fingerprint, found.detail))
    for role, ids in (("covered", entry.covered), ("gap", entry.gaps)):
        for topic_id in dict.fromkeys(ids):
            conn.execute("INSERT INTO attempt_topics VALUES (?, ?, ?, ?)",
                         (attempt_id, topic_id, topic(conn, topic_id)["area"], role))
    _finish_slot(conn, day, entry, attempt_id)

    after = progress(conn)
    db.set_meta(conn, "peak_level", str(after.level))
    return Recorded(attempt_id, after.xp - before.xp, before, after, streak_before,
                    streak(conn, today), first_today, days_away)


def prove(conn: sqlite3.Connection, plan_for, attempt_id: str, today: date,
          **given) -> Recorded:
    """Add proof to a passed attempt that was saved without any, and give its XP.

    `plan_for` maps a plan sha to the plan that was in force for the attempt.
    """
    row = _find(conn, attempt_id)
    plan = plan_for(row["plan_sha"])
    task = plan.task(row["task_type"])
    if task is None or task.proof not in rules.CODE_PROOFS:
        raise DevQuestError("That attempt doesn't need proof. It earns XP from its summary.")
    if row["result"] != "pass":
        raise DevQuestError("Only a pass can be proven.")
    if conn.execute("SELECT 1 FROM proofs WHERE attempt_id = ?", (row["id"],)).fetchone():
        raise DevQuestError("That attempt already has proof.")
    since = date.fromisoformat(row["day"])
    name, slug = account_problem(conn, plan, row["task_type"], row["topic_id"], row["item_id"])
    found = leetcode.verify(name, slug, since) if name else \
        proof.check(task.proof, since=since, **given)
    used = conn.execute(
        "SELECT a.day FROM proofs p JOIN attempts a ON a.id = p.attempt_id "
        "WHERE p.fingerprint = ?", (found.fingerprint,)).fetchone()
    if used:
        raise DevQuestError(f"That proof was already used on {used['day']}. "
                            "The same proof can't earn XP twice.")
    before, streak_before = progress(conn), streak(conn, today)
    conn.execute("INSERT INTO proofs VALUES (?, ?, ?, ?)",
                 (row["id"], found.kind, found.fingerprint, found.detail))
    conn.execute("UPDATE attempts SET base_xp = ? WHERE id = ?",
                 (task.xp_hints if row["hints"] else task.xp, row["id"]))
    after = progress(conn)
    db.set_meta(conn, "peak_level", str(after.level))
    return Recorded(row["id"], after.xp - before.xp, before, after, streak_before,
                    streak(conn, today), False, 0)


def _find(conn: sqlite3.Connection, attempt_id: str) -> sqlite3.Row:
    """The one attempt whose id starts with `attempt_id`."""
    rows = conn.execute("SELECT * FROM attempts WHERE id LIKE ? || '%'",
                        (attempt_id.replace("%", "").replace("_", ""),)).fetchall()
    if len(attempt_id) < 4 or len(rows) != 1:
        raise DevQuestError(f"No single attempt matches '{attempt_id}'. Give more of its id.")
    return rows[0]


# --- Undo --------------------------------------------------------------------


def describe(conn: sqlite3.Connection, attempt_id: str = "") -> dict:
    """One attempt, the latest by default, with the XP that removing it would take away."""
    if attempt_id:
        row = _find(conn, attempt_id)
    else:
        row = conn.execute(
            "SELECT * FROM attempts ORDER BY created_at DESC, id DESC LIMIT 1").fetchone()
        if row is None:
            raise DevQuestError("Nothing to undo.")
    named = conn.execute("SELECT title FROM topics WHERE id = ?", (row["topic_id"],)).fetchone()
    without = rules.progress(earned(conn, without=row["id"])).xp
    return {
        "id": row["id"], "day": row["day"], "type": row["task_type"], "topic": row["topic_id"],
        "topic_title": named["title"] if named else "", "item": row["item_id"],
        "result": row["result"], "xp": rules.progress(earned(conn)).xp - without,
    }


def history(conn: sqlite3.Connection, limit: int = 10) -> list[dict]:
    """The latest attempts, newest first."""
    rows = conn.execute(
        "SELECT id FROM attempts ORDER BY created_at DESC, id DESC LIMIT ?", (limit,)).fetchall()
    return [describe(conn, row["id"]) for row in rows]


def undo(conn: sqlite3.Connection, attempt_id: str) -> None:
    """Remove one attempt and its proof. This is the only way a level can drop."""
    row = _find(conn, attempt_id)
    for table, column in (("proofs", "attempt_id"), ("attempt_topics", "attempt_id"),
                          ("attempts", "id")):
        conn.execute(f"DELETE FROM {table} WHERE {column} = ?", (row["id"],))
    quest = conn.execute("SELECT * FROM daily_tasks WHERE attempt_id = ?", (row["id"],)).fetchone()
    if quest:
        # Another attempt of that day may tick the quest instead.
        other = conn.execute(
            "SELECT id FROM attempts WHERE day = ? AND task_type = ? AND id NOT IN "
            "(SELECT attempt_id FROM daily_tasks WHERE attempt_id IS NOT NULL) "
            "ORDER BY (topic_id = ?) DESC, (item_id = ?) DESC, created_at LIMIT 1",
            (quest["day"], quest["task_type"], quest["topic_id"], quest["item_id"])).fetchone()
        conn.execute("UPDATE daily_tasks SET attempt_id = ? WHERE day = ? AND slot = ?",
                     (other["id"] if other else None, quest["day"], quest["slot"]))
    level = rules.progress(earned(conn)).level
    db.set_meta(conn, "peak_level", str(min(int(db.get_meta(conn, "peak_level", "1")), level)))


def _finish_slot(conn: sqlite3.Connection, day: str, entry: Entry, attempt_id: str) -> None:
    """Tick off today's matching quest, preferring the same topic and problem."""
    conn.execute(
        "UPDATE daily_tasks SET attempt_id = ? WHERE day = ? AND slot = ("
        "SELECT slot FROM daily_tasks WHERE day = ? AND task_type = ? AND attempt_id IS NULL "
        "ORDER BY (topic_id = ?) DESC, (item_id = ?) DESC, slot LIMIT 1)",
        (attempt_id, day, day, entry.task_type, entry.topic, entry.item))

"""Pick today's quests. Once picked they stay the same all day."""

import sqlite3
from datetime import date, timedelta

from . import attempts, catalog, db, leetcode
from .plan import WEEKDAYS, Plan, Task


def _wanted(conn: sqlite3.Connection, plan: Plan, today: date) -> list[Task]:
    phase = plan.phase_on(today)
    if phase and phase.tasks:
        by_id = {t.id: t for t in plan.tasks}
        return [by_id[task_id] for task_id in phase.tasks]
    wanted: list[Task] = []
    for task in plan.tasks:
        if task.schedule == "weekdays" and WEEKDAYS[today.weekday()] not in task.weekdays:
            continue
        if task.schedule == "weekly":
            done = conn.execute(
                "SELECT 1 FROM attempts WHERE task_type = ? AND day > ? AND day < ?",
                (task.id, (today - timedelta(days=7)).isoformat(), today.isoformat())).fetchone()
            if done:
                continue
        wanted += [task] * task.count
    return wanted


def _pick_topic(plan: Plan, task: Task, rows: list, results: dict, today: date,
                chosen: set[str]) -> str:
    """The weakest suitable topic that hasn't just been practised."""
    def with_problems(row) -> bool:
        planned = plan.topic(row["id"])
        return bool(planned and planned.problems)

    if task.areas:
        areas = {a.lower() for a in task.areas}
        candidates = [r for r in rows if r["area"].lower() in areas]
    else:
        wants_problems = task.id == "leetcode"
        candidates = [r for r in rows if with_problems(r) == wants_problems] or rows
    phase = plan.phase_on(today)
    if phase and phase.focus:
        focus = {f.lower() for f in phase.focus}
        candidates = [r for r in candidates
                      if r["id"] in focus or r["area"].lower() in focus] or candidates
    if not candidates:
        return ""
    recent = (today - timedelta(days=1)).isoformat()

    def order(pair):
        index, row = pair
        history = results.get(row["id"], [])
        last = history[-1][0] if history else ""
        return (row["id"] in chosen, last >= recent, attempts.strength(history), last, index)

    return min(enumerate(candidates), key=order)[1]["id"]


LISTS = ("blind75", "neetcode150")


def problem_list(conn: sqlite3.Connection, plan: Plan) -> str:
    """The list the player picked, or else the one their goal names."""
    chosen = db.get_meta(conn, "problem_list")
    if chosen in LISTS:
        return chosen
    return "blind75" if "blind" in (plan.goal or "").lower() else "neetcode150"


def set_problem_list(conn: sqlite3.Connection, plan: Plan, chosen: str, today: date) -> None:
    """Remember the choice, and pick today's unsolved coding quests again by it."""
    db.set_meta(conn, "problem_list", chosen)
    for row in conn.execute("SELECT slot, topic_id FROM daily_tasks WHERE day = ? AND "
                            "task_type = 'leetcode' AND attempt_id IS NULL",
                            (today.isoformat(),)).fetchall():
        conn.execute("UPDATE daily_tasks SET item_id = ? WHERE day = ? AND slot = ?",
                     (_pick_problem(conn, plan, row["topic_id"]), today.isoformat(),
                      row["slot"]))


def _pick_problem(conn: sqlite3.Connection, plan: Plan, topic_id: str) -> str:
    """The first unsolved problem, or else the one practised longest ago."""
    planned = plan.topic(topic_id)
    if not planned or not planned.problems:
        return ""
    history = {
        r["item_id"]: (r["solved"], r["last"])
        for r in conn.execute(
            "SELECT item_id, MAX(result = 'pass') AS solved, MAX(created_at) AS last "
            "FROM attempts WHERE topic_id = ? GROUP BY item_id", (topic_id,))
    }
    short = catalog.blind75() if problem_list(conn, plan) == "blind75" else frozenset()
    return min(enumerate(planned.problems),
               key=lambda p: (*history.get(p[1].id, (0, "")),
                              leetcode.slug(p[1].url) not in short, p[0]))[1].id


def ensure(conn: sqlite3.Connection, plan: Plan, plan_sha: str, today: date) -> list[dict]:
    """Today's quests, choosing them first if needed."""
    day = today.isoformat()
    stamp = f"{day}:{plan_sha}"
    if db.get_meta(conn, "today_picked") != stamp:
        existing = conn.execute("SELECT * FROM daily_tasks WHERE day = ?", (day,)).fetchall()
        done = [r["task_type"] for r in existing]
        slot = max((r["slot"] for r in existing), default=0)
        rows = attempts.topics(conn)
        results = attempts.topic_results(conn)
        chosen = {r["topic_id"] for r in existing}
        for task in _wanted(conn, plan, today):
            if task.id in done:
                done.remove(task.id)
                continue
            topic_id = _pick_topic(plan, task, rows, results, today, chosen)
            item = _pick_problem(conn, plan, topic_id) if task.id == "leetcode" else ""
            chosen.add(topic_id)
            slot += 1
            conn.execute(
                "INSERT INTO daily_tasks (day, slot, task_type, topic_id, item_id) "
                "VALUES (?, ?, ?, ?, ?)", (day, slot, task.id, topic_id, item))
        db.set_meta(conn, "today_picked", stamp)
    # A quest chosen before its topic had problems gets one now.
    for row in conn.execute("SELECT slot, topic_id FROM daily_tasks WHERE day = ? AND "
                            "task_type = 'leetcode' AND item_id = '' AND attempt_id IS NULL",
                            (day,)).fetchall():
        item = _pick_problem(conn, plan, row["topic_id"])
        if item:
            conn.execute("UPDATE daily_tasks SET item_id = ? WHERE day = ? AND slot = ?",
                         (item, day, row["slot"]))
    return quests(conn, plan, today)


def quests(conn: sqlite3.Connection, plan: Plan, today: date) -> list[dict]:
    names = {r["id"]: r for r in attempts.topics(conn, include_archived=True)}
    found = []
    for row in conn.execute("SELECT * FROM daily_tasks WHERE day = ? ORDER BY slot",
                            (today.isoformat(),)):
        task = plan.task(row["task_type"])
        topic = names.get(row["topic_id"])
        planned = plan.topic(row["topic_id"])
        problem = next((p for p in planned.problems if p.id == row["item_id"]), None) \
            if planned else None
        found.append({
            "type": row["task_type"],
            "title": task.title if task else row["task_type"],
            "topic": row["topic_id"],
            "topic_title": topic["title"] if topic else "",
            "area": topic["area"] if topic else "",
            "item": row["item_id"],
            "item_title": problem.title if problem else "",
            "difficulty": problem.difficulty if problem else "",
            "url": problem.url if problem else "",
            "proof": task.proof if task else "summary",
            "xp": task.xp if task else 0,
            "xp_hints": task.xp_hints if task else 0,
            "done": row["attempt_id"] is not None,
        })
    return found

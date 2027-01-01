"""The dashboard shown inside Claude Code: plain text, no colours or prompts."""

import sqlite3
from datetime import date, timedelta

from . import attempts, checks, messages, rules, today, ui, update
from . import plan as plans

TITLE = (
    " ___  ___ __   __ ___  _   _ ___ ___ _____",
    "|   \\| __|\\ \\ / // _ \\| | | | __/ __|_   _|",
    "| |) | _|  \\ V /| (_) | |_| | _|\\__ \\ | |",
    "|___/|___|  \\_/  \\__\\_\\\\___/|___|___/ |_|",
)
MOVES = (
    ("/quest-menu", "this menu"), ("/quest", "today's quests"),
    ("/quest-review", "due reviews"), ("/quest-duel", "mock interview"),
    ("/quest-boss", "boss battle"), ("/quest-learn", "save what you learned"),
    ("/quest-report", "your progress"), ("/quest-check", "progress test"),
    ("/quest-plan", "change the plan"),
)


def week(xp_by_day: dict[date, int], day: date) -> str:
    """The last seven days, oldest first: the day's letter over a mark for XP earned."""
    days = [day - timedelta(days=n) for n in range(6, -1, -1)]
    hit, miss = ui.symbol("■", "#"), ui.symbol("·", ".")
    return "  ".join(f"{d:%a}"[:2] + (hit if xp_by_day.get(d, 0) else miss) for d in days)


def waiting(conn: sqlite3.Connection, plan: plans.Plan, day: date) -> list[str]:
    """What is due besides today's quests."""
    found = []
    due = len(attempts.due(conn, plan, day))
    if due:
        found.append(f"{ui.plural(due, 'review')} due")
    if attempts.boss_info(conn, plan, day)["due"]:
        found.append("a boss is waiting")
    check = checks.next_due(conn, day)
    if check and check <= day:
        found.append("progress check due")
    return found


def text(conn: sqlite3.Connection, day: date) -> str:
    lines = [*TITLE, f"v{update.current()}", ""]
    loaded = plans.load_active(conn, day)
    if loaded is None:
        return "\n".join([*lines, "No plan yet. Start with /quest-setup"])
    plan, sha = loaded
    progress = attempts.progress(conn)
    start = rules.total_xp_for_level(progress.level)
    end = progress.next_level_xp
    fraction = 1.0 if end is None else (progress.xp - start) / (end - start)
    streak = attempts.streak(conn, day)
    lines += [
        f"LEVEL {progress.level}  {progress.medal.upper()}   STREAK {ui.plural(streak, 'day')}"
        f"   TODAY +{progress.xp_by_day.get(day, 0)} XP",
        f"[{ui.bar(fraction, 30)}] {progress.xp}" + (f" / {end} XP" if end else " XP"),
        f"This week: {week(progress.xp_by_day, day)}",
    ]
    if progress.waiting_gate:
        lines.append(f"Level {progress.waiting_gate} is locked until you beat a boss.")
    goal = ui.goal_line(plan, day)
    if goal:
        lines.append(goal)

    quests = today.ensure(conn, plan, sha, day)
    done = sum(q["done"] for q in quests)
    lines += ["", f"TODAY'S QUESTS  {done}/{len(quests)}"]
    lines += [ui.quest_line(n, q) for n, q in enumerate(quests, 1)]

    also = waiting(conn, plan, day)
    if also:
        lines.append("Also: " + ", ".join(also))

    lines += ["", "YOUR MOVES"]
    lines += [f"  {command:<15}{what}" for command, what in MOVES]
    lines += ["", messages.pick(conn, "greeting")]
    return "\n".join(lines)


def banner(level_up: int | None, medal: str | None, streak: int | None) -> list[str]:
    """Celebrations as text, for where animations can't play."""
    found = []
    for title in (f"LEVEL UP!  LEVEL {level_up}" if level_up else None,
                  f"NEW MEDAL: {medal.upper()}" if medal else None,
                  f"{streak}-DAY STREAK!" if streak else None):
        if title:
            edge = "+" + "=" * (len(title) + 10) + "+"
            found += [edge, f"|  *  {title}  *  |", edge]
    return found

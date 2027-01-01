"""One status line for Claude Code. It skips Typer and Rich to stay fast, and never fails."""

import sqlite3
import sys
from datetime import date


def line(today: date) -> str:
    # Only the pure rule modules are imported: the rest of DevQuest is too slow to load here.
    from . import paths, rules, scheduling

    if not paths.database().exists():
        return "DevQuest"
    conn = sqlite3.connect(paths.database(), timeout=0.2)
    try:
        progress = rules.progress(
            rules.Earned(date.fromisoformat(day), kind, result, xp)
            for day, kind, result, xp in conn.execute(
                "SELECT day, task_type, result, base_xp FROM attempts ORDER BY created_at, id"))
        peak = conn.execute("SELECT value FROM meta WHERE key = 'peak_level'").fetchone()
        done, total = conn.execute(
            "SELECT COUNT(attempt_id), COUNT(*) FROM daily_tasks WHERE day = ?",
            (today.isoformat(),)).fetchone()
    finally:
        conn.close()
    level = max(progress.level, int(peak[0]) if peak else 1)
    streak = scheduling.streak([d for d, xp in progress.xp_by_day.items() if xp > 0], today)
    start = rules.total_xp_for_level(progress.level)
    end = progress.next_level_xp
    filled = 10 if end is None else max(0, min(10, int(10 * (progress.xp - start) / (end - start))))
    bar = "\u2588" * filled + "\u2591" * (10 - filled)
    parts = [f"Lv {level} {rules.medal(level)} {bar}", f"{progress.xp} XP", f"streak {streak}",
             f"today {done}/{total}" if total else "today: run quest today"]
    return "DevQuest | " + " | ".join(parts)


def main() -> None:
    try:
        text = line(date.today())
    except Exception:  # a status line must never show an error
        text = "DevQuest"
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # pyright: ignore
        print(text)
    except Exception:
        pass

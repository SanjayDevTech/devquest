"""One status line for Claude Code. It skips Typer and Rich to stay fast, and never fails."""

import sys
from datetime import date


def line(today: date) -> str:
    from . import attempts, db

    with db.session() as conn:
        progress = attempts.progress(conn)
        streak = attempts.streak(conn, today)
        done, total = conn.execute(
            "SELECT COUNT(attempt_id), COUNT(*) FROM daily_tasks WHERE day = ?",
            (today.isoformat(),)).fetchone()
    parts = [f"Lv {progress.level} {progress.medal}", f"{progress.xp} XP", f"streak {streak}",
             f"today {done}/{total}" if total else "today: run quest today"]
    return "DevQuest | " + " | ".join(parts)


def main() -> None:
    try:
        text = line(date.today())
    except Exception:  # a status line must never show an error
        text = "DevQuest"
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        print(text)
    except Exception:
        pass

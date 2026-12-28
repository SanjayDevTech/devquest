"""Terminal output that works in PowerShell, cmd and Linux shells."""

import json
import sys
from datetime import date

from rich.console import Console

from .plan import Plan


def setup_streams() -> None:
    """Use UTF-8 for pipes, and never crash on a symbol the terminal can't show."""
    for stream in (sys.stdout, sys.stderr):
        if not hasattr(stream, "reconfigure"):
            continue
        if stream.isatty():
            stream.reconfigure(errors="replace")
        else:
            stream.reconfigure(encoding="utf-8", errors="replace")


def console() -> Console:
    return Console(highlight=False)


def say(text: str = "", style: str | None = None) -> None:
    """Print text as it is: brackets in topics or notes aren't treated as markup."""
    console().print(text, style=style, markup=False, soft_wrap=True)


def emit_json(data: object) -> None:
    print(json.dumps(data, indent=2, default=str))


def symbol(fancy: str, plain: str) -> str:
    try:
        fancy.encode(sys.stdout.encoding or "ascii")
    except (UnicodeEncodeError, LookupError):
        return plain
    return fancy


def bar(fraction: float, width: int = 24) -> str:
    filled = round(max(0.0, min(1.0, fraction)) * width)
    return symbol("█", "#") * filled + symbol("░", "-") * (width - filled)


def plural(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def goal_line(plan: Plan, today: date) -> str | None:
    """Days until the goal date, or None when there is no date."""
    if plan.goal_date is None:
        return None
    days = (plan.goal_date - today).days
    if days < 0:
        return (f"The goal date ({plan.goal_date}) has passed. Want to move it? "
                "Ask /quest-plan when you're ready. Nothing is lost.")
    if plan.date_status == "tentative":
        return f"About {plural(days, 'day')} to your goal (tentative)"
    return f"{plural(days, 'day')} to your goal"


def quest_line(number: int, quest: dict) -> str:
    mark = symbol("✔", "[x]") if quest["done"] else symbol("○", "[ ]")
    detail = " - ".join(p for p in (quest["topic_title"], quest["item_title"]) if p)
    difficulty = f" ({quest['difficulty']})" if quest["difficulty"] else ""
    return (f"  {mark} {number}. {quest['title']}: {detail or 'your choice'}{difficulty}"
            f"  [{quest['xp']} XP]")


def review_line(review: dict) -> str:
    item = f" - {review['item_title'] or review['item']}" if review["item"] else ""
    return f"  {review['title']}{item} ({review['area']}), due {review['due']}"

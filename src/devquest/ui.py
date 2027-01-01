"""Terminal output that works in PowerShell, cmd and Linux shells."""

import json
import re
import sys
from datetime import date

from rich.console import Console
from rich.padding import Padding
from rich.panel import Panel
from rich.text import Text

from . import stage
from .plan import Plan


def setup_streams() -> None:
    """Use UTF-8 for pipes, and never crash on a symbol the terminal can't show."""
    for stream in (sys.stdout, sys.stderr):
        if not hasattr(stream, "reconfigure"):
            continue
        if stream.isatty():
            stream.reconfigure(errors="replace")  # pyright: ignore
        else:
            stream.reconfigure(encoding="utf-8", errors="replace")  # pyright: ignore


def console() -> Console:
    return stage.console() if stage.active else Console(highlight=False)


def say(text: str = "", style: str | None = None) -> None:
    """Print text as it is: brackets in topics or notes aren't treated as markup."""
    console().print(text, style=style, markup=False, soft_wrap=True)


def ask(question: str) -> str:
    """A line typed after `question`, as `input()` gives it."""
    return stage.active.text(question) if stage.active else input(question)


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
                "Change my plan (or /quest-plan) when you're ready. Nothing is lost.")
    if plan.date_status == "tentative":
        return f"About {plural(days, 'day')} to your goal (tentative)"
    return f"{plural(days, 'day')} to your goal"


def quest_subject(quest: dict) -> str:
    """Topic and problem, or only the problem when naming the topic would give it away."""
    topic = "" if quest.get("pattern_hidden") else quest["topic_title"]
    return " - ".join(p for p in (topic, quest["item_title"]) if p)


def quest_line(number: int, quest: dict) -> str:
    mark = symbol("✔", "[x]") if quest["done"] else symbol("○", "[ ]")
    detail = quest_subject(quest)
    difficulty = f" ({quest['difficulty']})" if quest["difficulty"] else ""
    return (f"  {mark} {number}. {quest['title']}: {detail or 'your choice'}{difficulty}"
            f"  [{quest['xp']} XP]")


def review_line(review: dict) -> str:
    item = f" - {review['item_title'] or review['item']}" if review["item"] else ""
    if review.get("pattern_hidden"):
        return f"  {item.removeprefix(' - ')}, due {review['due']}"
    return f"  {review['title']}{item} ({review['area']}), due {review['due']}"


READING_WIDTH = 78  # longer lines are harder to follow


def paragraphs(text: str) -> list[str]:
    """Blank-line blocks, with a wall of sentences cut into pairs. Lists stay as they are."""
    found = []
    for block in re.split(r"\n\s*\n", text.strip()):
        if len(block) > 240 and "\n" not in block:
            sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", block)
            found += [" ".join(sentences[i:i + 2]) for i in range(0, len(sentences), 2)]
        elif block:
            found.append(block)
    return found


_hint = ""  # shown inside the next input line


def split_hint(text: str) -> tuple[str, str]:
    """`(message without the HINT line, hint)`."""
    found = re.search(r"^[ \t]*HINT:[ \t]*(.*)$", text, re.MULTILINE)
    if not found:
        return text.strip(), ""
    return (text[:found.start()] + text[found.end():]).strip(), found[1].strip()


def take_hint() -> str:
    """The hint for the input line being opened, used once."""
    global _hint
    hint, _hint = _hint, ""
    return hint


def split_ask(text: str) -> tuple[str, str]:
    """`(explanation, what the player must answer)`."""
    body, mark, ask = text.rpartition("ASK:")
    if mark:
        return body.strip(), ask.strip()
    blocks = paragraphs(text)
    if blocks and "?" in blocks[-1]:
        return "\n\n".join(blocks[:-1]), blocks[-1]
    return text.strip(), ""


def reply(text: str) -> None:
    """A message from Pip: spaced-out explanation, then the question in its own box."""
    screen = console()
    width = min(screen.width, READING_WIDTH)
    global _hint
    text, _hint = split_hint(text)
    body, ask = split_ask(text)
    screen.print("\nPip", style="bold bright_cyan")
    for block in paragraphs(body):
        screen.print(Padding(Text(block), (0, 0, 1, 2)), width=width)
    if ask:
        screen.print(Panel(Text(ask, style="bold"), title="Your turn", title_align="left",
                           border_style="bright_yellow", padding=(0, 2)), width=width)


UNDO_NOTE = "Importing an export made before this would bring it back."


def attempt_line(entry: dict) -> str:
    """One saved attempt, as shown before it is removed."""
    subject = " - ".join(p for p in (entry["topic_title"] or entry["topic"], entry["item"]) if p)
    return (f"{entry['id'][:8]}  {entry['day']}  {entry['type']:<9} {entry['result']:<7} "
            f"{entry['xp']:>3} XP  {subject}").rstrip()

"""Share cards: a 1080 x 1080 image and a caption to post yourself. Nothing is sent anywhere.

A card holds only the fields of `Card`, so goals, topics, scores, notes and
paths can't reach the image or the caption.
"""

import math
import os
import random
import shutil
import sqlite3
import subprocess
from dataclasses import dataclass
from datetime import date, timedelta
from importlib import resources
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import attempts, paths

PERIODS = {"day": 1, "week": 7, "month": 30}
TITLES = {"day": "Today", "week": "My week", "month": "My month"}
SIZE = 1080
MEDAL_COLOURS = {
    "Bronze": ((205, 127, 50), (138, 82, 30)),
    "Silver": ((199, 205, 214), (120, 128, 142)),
    "Gold": ((242, 195, 66), (163, 120, 18)),
    "Platinum": ((160, 226, 222), (64, 138, 140)),
    "Diamond": ((150, 196, 255), (74, 98, 190)),
}
WHITE, MUTED = (242, 244, 250), (152, 162, 189)


@dataclass(frozen=True)
class Card:
    period: str
    start: date
    end: date
    streak: int
    xp: int
    level: int
    medal: str
    tasks: int
    learned: str = ""
    name: str = ""
    done: int = 0  # today's quests, counted only
    total: int = 0


def gather(conn: sqlite3.Connection, period: str, today: date, learned: str = "",
           name: str = "") -> Card | None:
    """The numbers for a period, or None when nothing was completed in it."""
    start = today - timedelta(days=PERIODS[period] - 1)
    tasks = conn.execute(
        "SELECT COUNT(*) FROM attempts WHERE day BETWEEN ? AND ? "
        "AND (result = 'pass' OR base_xp > 0)", (start.isoformat(), today.isoformat())
    ).fetchone()[0]
    if not tasks:
        return None
    progress = attempts.progress(conn)
    xp = sum(v for day, v in progress.xp_by_day.items() if start <= day <= today)
    done, total = conn.execute(
        "SELECT COUNT(attempt_id), COUNT(*) FROM daily_tasks WHERE day = ?",
        (today.isoformat(),)).fetchone()
    if period != "day":
        done = total = 0
    return Card(period, start, today, attempts.streak(conn, today), xp, progress.level,
                progress.medal, tasks, " ".join(learned.split())[:120],
                " ".join(name.split())[:40], done, total)


def caption(card: Card) -> str:
    who = f"{card.name}'s" if card.name else "My"
    when = {"day": "day", "week": "week", "month": "month"}[card.period]
    tasks = "task" if card.tasks == 1 else "tasks"
    text = (f"{who} {when} on DevQuest: {card.xp} XP, {card.tasks} {tasks} completed, "
            f"{card.streak}-day streak. Level {card.level} ({card.medal}).")
    return f"{text}\nLearned: {card.learned}" if card.learned else text


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    name = "Poppins-Bold.ttf" if bold else "Poppins-Regular.ttf"
    with resources.as_file(resources.files("devquest") / "data" / "fonts" / name) as path:
        return ImageFont.truetype(str(path), size)


def _fit(draw: ImageDraw.ImageDraw, text: str, size: int, width: int,
         bold: bool = False) -> ImageFont.FreeTypeFont:
    font = _font(size, bold)
    while draw.textlength(text, font=font) > width and size > 16:
        size -= 2
        font = _font(size, bold)
    return font


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, width: int) -> list[str]:
    lines = [""]
    for word in text.split():
        candidate = f"{lines[-1]} {word}".strip()
        if draw.textlength(candidate, font=font) <= width or not lines[-1]:
            lines[-1] = candidate
        else:
            lines.append(word)
    return lines


# --- The artwork: drawn here, so it is original and works offline ---------------

INK, DEEP = (38, 52, 74), (44, 66, 82)
CREAM, SOFT, MIST = (246, 239, 224), (190, 204, 208), (150, 182, 184)
# Pip in pixels: C body, W screen, K face, Y antenna light, "." empty.
PIP = (
    "......YY......",
    "......CC......",
    "..CCCCCCCCCC..",
    "..CWWWWWWWWC..",
    "..CWKWWWWKWC..",
    "..CWKWWWWKWC..",
    "..CWWWWWWWWC..",
    "..CWKWWWWKWC..",
    "..CWWKKKKWWC..",
    "..CCCCCCCCCC..",
    "CC..CCCCCC..CC",
    "CCCCCCCCCCCCCC",
    "....CCCCCC....",
    "...CCC..CCC...",
)


def _blend(top: tuple, bottom: tuple, mix: float) -> tuple:
    return tuple(round(a + (b - a) * mix) for a, b in zip(top, bottom, strict=True))


def _headline(card: Card) -> tuple[str, str]:
    """The words above the picture and the line below it."""
    if card.period == "day" and card.total:
        if card.done >= card.total:
            return "Quest complete", "A good day's work. Rest well."
        return "Almost there", "One small step left, when you're ready."
    return {"day": "Today", "week": "My week", "month": "My month"}[card.period], \
        "Slow and steady."


def _scene(draw: ImageDraw.ImageDraw, seed: int) -> None:
    """A quiet evening: a low moon over soft hills."""
    for y in range(SIZE):
        mix = min(1.0, y / 700)
        draw.line([(0, y), (SIZE, y)], fill=_blend((52, 70, 106), (206, 180, 176), mix ** 1.6))
    stars = random.Random(seed)  # the same day draws the same sky
    for _ in range(28):
        side = stars.randrange(50, 190), stars.randrange(890, SIZE - 50)
        x = stars.choice(side)  # clear of the words
        y = stars.randrange(50, 330)
        draw.ellipse((x - 1, y - 1, x + 2, y + 2), fill=(226, 224, 220))
    for radius, mix in ((200, 0.12), (170, 0.22), (140, 1.0)):  # a soft halo, then the moon
        under = _blend((52, 70, 106), (206, 180, 176), (470 / 700) ** 1.6)
        draw.ellipse((540 - radius, 470 - radius, 540 + radius, 470 + radius),
                     fill=_blend(under, CREAM, mix))
    for base, height, length, shift, colour in (
            (640, 46, 640, 0.6, (132, 152, 164)), (700, 38, 520, 3.4, (92, 124, 134)),
            (752, 24, 760, 1.9, DEEP)):
        ridge = [(x, base + height * math.sin(x / length * math.tau + shift))
                 for x in range(0, SIZE + 12, 12)]
        draw.polygon([(0, SIZE), *ridge, (SIZE, SIZE)], fill=colour)


def _pip(draw: ImageDraw.ImageDraw, x: int, y: int, cell: int, flag: tuple) -> None:
    """Pip resting on the hill with a small flag; (x, y) is the top left."""
    colours = {"C": (124, 178, 180), "W": CREAM, "K": INK, "Y": (232, 204, 140)}
    pole = x + 14 * cell + 8
    draw.line([(pole, y + 3 * cell), (pole, y + 14 * cell)], fill=INK, width=5)
    draw.polygon([(pole, y + 3 * cell), (pole + 70, y + 4.4 * cell), (pole, y + 6 * cell)],
                 fill=flag)
    for row, line in enumerate(PIP):
        for column, key in enumerate(line):
            if key != ".":
                left, top = x + column * cell, y + row * cell
                draw.rectangle((left, top, left + cell - 1, top + cell - 1), fill=colours[key])


def render(card: Card, path: Path) -> None:
    image = Image.new("RGB", (SIZE, SIZE))
    draw = ImageDraw.Draw(image)
    medal, _ = MEDAL_COLOURS[card.medal]
    soft_medal = _blend(medal, CREAM, 0.35)
    _scene(draw, card.end.toordinal())
    headline, motto = _headline(card)

    draw.text((540, 92), "d e v q u e s t", font=_font(28), fill=SOFT, anchor="mm")
    draw.text((540, 172), headline, font=_fit(draw, headline, 78, 920, True), fill=CREAM,
              anchor="mm")
    span = f"{card.end:%d %B %Y}" if card.period == "day" else (
        f"{card.start:%d %b} to {card.end:%d %b %Y}")
    who = f"{card.name}   ·   {span}" if card.name else span
    draw.text((540, 246), who, font=_fit(draw, who, 30, 900), fill=SOFT, anchor="mm")

    _pip(draw, 540 - 7 * 16, 516, 16, soft_medal)

    if card.total:  # a dot for each of today's quests
        shown = min(card.total, 10)
        for n in range(shown):
            x = 540 + (n - (shown - 1) / 2) * 46
            draw.ellipse((x - 11, 806, x + 11, 828), outline=CREAM, width=3,
                         fill=CREAM if n < card.done else None)
        draw.text((540, 862), f"{card.done} of {card.total} quests", font=_font(26), fill=SOFT,
                  anchor="mm")

    stats = ((f"+{card.xp}", "XP"), (str(card.tasks), "tasks done"),
             (str(card.streak), "day streak"), (str(card.level), f"level · {card.medal}"))
    for index, (value, label) in enumerate(stats):
        x = 165 + index * 250
        draw.text((x, 924), value, font=_fit(draw, value, 52, 200, True),
                  fill=soft_medal if index == 3 else CREAM, anchor="mm")
        draw.text((x, 966), label, font=_fit(draw, label, 23, 220), fill=MIST, anchor="mm")

    words = f"Learned: {card.learned}" if card.learned else motto
    lines = _wrap(draw, words, _font(27), 940)[:2]
    for n, text in enumerate(lines):
        draw.text((540, 1028 - (len(lines) - 1 - n) * 34), text,
                  font=_fit(draw, text, 27, 960), fill=SOFT, anchor="mm")

    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, "PNG")


def target(card: Card) -> Path:
    return paths.home() / "cards" / f"devquest-{card.period}-{card.end}.png"


def show(path: Path) -> bool:
    """Open the picture in the computer's image viewer. False when there is none."""
    try:
        if os.name == "nt":
            os.startfile(path)
        elif opener := shutil.which("xdg-open"):
            subprocess.Popen([opener, str(path)], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        else:
            return False
    except OSError:
        return False
    return True

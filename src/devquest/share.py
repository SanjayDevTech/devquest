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

# Where people get DevQuest, added to every caption.
HOMEPAGE = "https://devquest-claude.vercel.app/"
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
    if card.learned:
        text += f"\nLearned: {card.learned}"
    return f"{text}\nPlay it yourself, free and open source: {HOMEPAGE}"


def _family(text: str) -> str:
    """Poppins, or Noto Sans for the Greek, Cyrillic and accented letters Poppins lacks.

    Noto Sans has no Devanagari, which Poppins does, so such text stays with Poppins.
    """
    def has(*ranges) -> bool:
        return any(low <= ord(char) <= high for char in text for low, high in ranges)

    lacking = has((0x100, 0x24F), (0x370, 0x52F), (0x1E00, 0x1FFF))
    return "NotoSans" if lacking and not has((0x900, 0x97F)) else "Poppins"


def _font(size: int, bold: bool = False, text: str = "") -> ImageFont.FreeTypeFont:
    name = f"{_family(text)}-{'Bold' if bold else 'Regular'}.ttf"
    with resources.as_file(resources.files("devquest") / "data" / "fonts" / name) as path:
        return ImageFont.truetype(str(path), size)


def _fit(draw: ImageDraw.ImageDraw, text: str, size: int, width: int,
         bold: bool = False, like: str = "") -> ImageFont.FreeTypeFont:
    """`like` picks the font for a line that is part of a longer text."""
    font = _font(size, bold, like or text)
    while draw.textlength(text, font=font) > width and size > 16:
        size -= 2
        font = _font(size, bold, like or text)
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

INK, DEEP = (32, 34, 70), (38, 52, 96)
CREAM, SOFT, MIST = (255, 244, 220), (232, 226, 240), (172, 196, 232)
GOLD, CORAL, TEAL = (255, 200, 87), (244, 122, 104), (86, 196, 186)
SKY, GLOW = (62, 66, 138), (250, 166, 120)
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
            return "Quest complete!", "A good day's work. See you tomorrow."
        return "Almost there!", "One more quest and the day is yours."
    return {"day": "Today", "week": "My week", "month": "My month"}[card.period], \
        "Slow and steady."


def _sky(y: int) -> tuple:
    return _blend(SKY, GLOW, min(1.0, y / 700) ** 1.5)


def _scene(draw: ImageDraw.ImageDraw, seed: int, party: bool) -> None:
    """Sunrise over round hills, with sun rays and, for a finished day, confetti."""
    for y in range(SIZE):
        draw.line([(0, y), (SIZE, y)], fill=_sky(y))
    for n in range(0, 24, 2):  # soft rays behind Pip
        a, b = math.tau * n / 24, math.tau * (n + 1) / 24
        draw.polygon([(540, 560), (540 + 700 * math.cos(a), 560 + 700 * math.sin(a)),
                      (540 + 700 * math.cos(b), 560 + 700 * math.sin(b))],
                     fill=_blend(_sky(470), CREAM, 0.13))
    for radius, mix in ((230, 0.35), (190, 1.0)):
        draw.ellipse((540 - radius, 560 - radius, 540 + radius, 560 + radius),
                     fill=_blend(_sky(470), GOLD, mix))
    for base, height, length, shift, colour in (
            (650, 52, 620, 0.6, (116, 108, 172)), (708, 40, 500, 3.4, (70, 112, 150)),
            (756, 24, 760, 1.9, DEEP)):
        ridge = [(x, base + height * math.sin(x / length * math.tau + shift))
                 for x in range(0, SIZE + 12, 12)]
        draw.polygon([(0, SIZE), *ridge, (SIZE, SIZE)], fill=colour)
    luck = random.Random(seed)  # the same day draws the same confetti
    for n in range(70 if party else 24):
        x = luck.choice((luck.randrange(40, 250), luck.randrange(830, SIZE - 40)))
        y, r = luck.randrange(50, 640), luck.randrange(6, 12)
        colour = (GOLD, CORAL, TEAL, CREAM)[n % 4]
        if n % 3 == 0:
            draw.ellipse((x - r / 2, y - r / 2, x + r / 2, y + r / 2), fill=colour)
        else:
            angle = luck.random() * math.pi
            dx, dy = r * math.cos(angle), r * math.sin(angle)
            draw.line([(x - dx, y - dy), (x + dx, y + dy)], fill=colour, width=6)


def _pip(draw: ImageDraw.ImageDraw, x: int, y: int, cell: int, flag: tuple) -> None:
    """Pip resting on the hill with a small flag; (x, y) is the top left."""
    colours = {"C": TEAL, "W": CREAM, "K": INK, "Y": CORAL}
    pole = x + 14 * cell + 8
    draw.line([(pole, y + cell), (pole, y + 14 * cell)], fill=INK, width=8)
    draw.polygon([(pole, y + cell), (pole + 110, y + 3 * cell), (pole, y + 5 * cell)],
                 fill=flag, outline=INK, width=4)
    for shadow in (7, 0):
        for row, line in enumerate(PIP):
            for column, key in enumerate(line):
                if key != ".":
                    left, top = x + column * cell + shadow, y + row * cell + shadow
                    draw.rectangle((left, top, left + cell - 1, top + cell - 1),
                                   fill=INK if shadow else colours[key])


def render(card: Card, path: Path) -> None:
    image = Image.new("RGB", (SIZE, SIZE))
    draw = ImageDraw.Draw(image)
    medal, _ = MEDAL_COLOURS[card.medal]
    soft_medal = _blend(medal, CREAM, 0.2)
    headline, motto = _headline(card)
    _scene(draw, card.end.toordinal(), bool(card.total) and card.done >= card.total)

    draw.text((540, 88), "D E V Q U E S T", font=_font(30, True), fill=GOLD, anchor="mm")
    font = _fit(draw, headline, 94, 920, True)
    draw.text((540, 180), headline, font=font, fill=INK, anchor="mm")
    draw.text((540, 173), headline, font=font, fill=CREAM, anchor="mm")
    span = f"{card.end:%d %B %Y}" if card.period == "day" else (
        f"{card.start:%d %b} to {card.end:%d %b %Y}")
    who = f"{card.name}   ·   {span}" if card.name else span
    draw.text((540, 268), who, font=_fit(draw, who, 30, 900), fill=SOFT, anchor="mm")

    _pip(draw, 540 - 7 * 20, 456, 20, soft_medal)

    if card.total:  # a dot for each of today's quests
        shown = min(card.total, 10)
        for n in range(shown):
            x = 540 + (n - (shown - 1) / 2) * 46
            draw.ellipse((x - 11, 806, x + 11, 828), outline=CREAM, width=3,
                         fill=GOLD if n < card.done else None)
        draw.text((540, 862), f"{card.done} of {card.total} quests", font=_font(26), fill=SOFT,
                  anchor="mm")

    stats = ((f"+{card.xp}", "XP"), (str(card.tasks), "tasks done"),
             (str(card.streak), "day streak"), (str(card.level), f"level · {card.medal}"))
    for index, (value, label) in enumerate(stats):
        x = 165 + index * 250
        draw.text((x, 924), value, font=_fit(draw, value, 52, 200, True),
                  fill=(GOLD, CREAM, CORAL, soft_medal)[index], anchor="mm")
        draw.text((x, 966), label, font=_fit(draw, label, 23, 220), fill=MIST, anchor="mm")

    words = f"Learned: {card.learned}" if card.learned else motto
    lines = _wrap(draw, words, _font(27, text=words), 940)[:2]
    for n, text in enumerate(lines):
        draw.text((540, 1028 - (len(lines) - 1 - n) * 34), text,
                  font=_fit(draw, text, 27, 960, like=words), fill=SOFT, anchor="mm")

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

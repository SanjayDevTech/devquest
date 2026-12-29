"""Share cards: images in three shapes and a caption to post yourself. Nothing is sent anywhere.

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

from . import attempts, paths, rules

# Where people get DevQuest, added to every caption.
HOMEPAGE = "https://devquest-claude.vercel.app/"
PERIODS = {"day": 1, "week": 7, "month": 30}
TITLES = {"day": "Today", "week": "My week", "month": "My month"}
# Width and height of each shape.
SHAPES = {"square": (1080, 1080), "story": (1080, 1920), "wide": (1920, 1080)}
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
    days: tuple[int, ...] = ()  # XP per day for the chart, oldest first, ending on `end`
    to_next: float = 1.0  # how far through the current level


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
    shown = 30 if period == "month" else 7
    days = tuple(progress.xp_by_day.get(today - timedelta(days=n), 0)
                 for n in range(shown - 1, -1, -1))
    floor, ceiling = rules.total_xp_for_level(progress.level), progress.next_level_xp
    to_next = 1.0 if ceiling is None else (progress.xp - floor) / (ceiling - floor)
    return Card(period, start, today, attempts.streak(conn, today), xp, progress.level,
                progress.medal, tasks, " ".join(learned.split())[:120],
                " ".join(name.split())[:40], done, total, days, min(1.0, max(0.0, to_next)))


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

NIGHT, PANEL, INK = (20, 23, 58), (38, 43, 92), (32, 34, 70)
CREAM, SOFT = (255, 244, 220), (195, 198, 232)
GOLD, CORAL, TEAL = (255, 200, 87), (244, 122, 104), (86, 196, 186)
SHADOW = (10, 12, 34)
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


def _headline(card: Card) -> tuple[str, str, str]:
    """The headline, its highlighted last word and the line used when nothing was learned."""
    if card.period == "day" and card.total:
        left = card.total - card.done
        if left <= 0:
            return "Quest ", "complete.", "A good day's work. See you tomorrow."
        return "Almost ", "there.", f"{left} to go and the day is yours."
    if card.period == "day":
        return "", "Today.", "Slow and steady."
    return "My ", f"{card.period}.", "Slow and steady."


def _backdrop(width: int, height: int, seed: int, party: bool, clear: tuple) -> Image.Image:
    """A night sky with a dawn glow, a grid of pixels and, for a finished day, confetti."""
    small = Image.new("RGB", (width // 8, height // 8))
    draw = ImageDraw.Draw(small)
    reach = math.hypot(*small.size) * 0.75
    for y in range(small.height):
        for x in range(small.width):
            dawn = max(0.0, 1 - math.hypot(x - small.width, y - small.height) / reach)
            dusk = max(0.0, 1 - math.hypot(x, y) / reach)
            colour = _blend(NIGHT, (150, 78, 112), dawn ** 1.4)
            draw.point((x, y), fill=_blend(colour, (66, 70, 160), dusk ** 1.6))
    image = small.resize((width, height), Image.Resampling.BICUBIC)
    draw = ImageDraw.Draw(image)
    for y in range(20, height, 40):
        for x in range(20, width, 40):
            draw.rectangle((x, y, x + 3, y + 3), fill=_blend(image.getpixel((x, y)), SOFT, 0.14))
    if party:
        luck = random.Random(seed)  # the same day draws the same confetti
        for n in range(width * height // 16000):
            x, y = luck.randrange(8, width - 20), luck.randrange(8, height - 20)
            r = luck.choice((8, 10, 14))
            if any(a - r < x < c and b - r < y < d for a, b, c, d in clear):
                continue  # keep it off the words
            draw.rectangle((x, y, x + r, y + r), fill=(GOLD, CORAL, TEAL, CREAM)[n % 4])
    return image


def _pip(draw: ImageDraw.ImageDraw, x: int, y: int, cell: int, flag: tuple) -> None:
    """Pip with a small flag; (x, y) is the top left."""
    colours = {"C": TEAL, "W": CREAM, "K": INK, "Y": CORAL}
    pole = x + 14 * cell + cell // 2
    draw.line([(pole, y + cell), (pole, y + 14 * cell)], fill=CREAM, width=max(4, cell // 3))
    draw.polygon([(pole, y + cell), (pole + 6 * cell, y + 3 * cell), (pole, y + 5 * cell)],
                 fill=flag)
    for shadow in (cell // 2, 0):
        for row, line in enumerate(PIP):
            for column, key in enumerate(line):
                if key != ".":
                    left, top = x + column * cell + shadow, y + row * cell + shadow
                    draw.rectangle((left, top, left + cell - 1, top + cell - 1),
                                   fill=SHADOW if shadow else colours[key])


def _text(draw, xy, text: str, size: int, width: float, fill, bold: bool = False,
          anchor: str = "ls") -> None:
    draw.text(xy, text, font=_fit(draw, text, size, int(width), bold), fill=fill, anchor=anchor)


def _tile(draw: ImageDraw.ImageDraw, box: tuple, fill: tuple, label: str,
          ink: tuple) -> None:
    """A square-cornered tile with a hard shadow and a small label."""
    x0, y0, x1, y1 = box
    draw.rounded_rectangle((x0 + 10, y0 + 10, x1 + 10, y1 + 10), radius=14, fill=SHADOW)
    draw.rounded_rectangle(box, radius=14, fill=fill)
    _text(draw, (x0 + 26, y0 + 40), label, 22, x1 - x0 - 52, ink, True)


def _tiles(draw: ImageDraw.ImageDraw, card: Card, box: tuple, motto: str) -> None:
    """The numbers, as a block of tiles filling `box`."""
    x0, y0, x1, y1 = box
    gap, width, height = 24, x1 - x0, y1 - y0
    first, second = y0 + int(height * 0.46), y0 + int(height * 0.72)
    middle = x0 + width // 2
    medal = _blend(MEDAL_COLOURS[card.medal][0], CREAM, 0.15)

    _tile(draw, (x0, y0, middle - gap // 2, first - gap), GOLD, "XP EARNED", INK)
    _text(draw, (x0 + 26, first - gap - 34), f"+{card.xp}",
          min(150, int(height * 0.24)), width // 2 - 64, INK, True)

    half = (first - gap - y0 - gap) // 2
    left, right = middle + gap // 2, x1
    _tile(draw, (left, y0, right, y0 + half), PANEL, "LEVEL", SOFT)
    big = min(58, int(half * 0.42))
    _text(draw, (left + 26, y0 + half - 18), f"{card.level} · {card.medal}", big,
          right - left - 52, medal, True)
    top = y0 + half + gap
    if card.total:
        _tile(draw, (left, top, right, first - gap), CREAM, "QUESTS TODAY", INK)
        _text(draw, (left + 26, first - gap - 18), f"{card.done} of {card.total}", big, 240,
              INK, True)
        for n in range(min(card.total, 5)):
            x = right - 40 - (min(card.total, 5) - 1 - n) * 40
            y = first - gap - 44
            draw.rectangle((x - 14, y - 14, x + 14, y + 14), outline=INK, width=4,
                           fill=TEAL if n < card.done else None)
    else:
        span = (card.end - card.start).days + 1
        active = sum(1 for xp in card.days[-span:] if xp > 0)
        _tile(draw, (left, top, right, first - gap), CREAM, "ACTIVE DAYS", INK)
        _text(draw, (left + 26, first - gap - 18), f"{active} of {span}", big, right - left - 52,
              INK, True)

    third = (width - 2 * gap) // 3
    stats = (("STREAK", str(card.streak), "day" if card.streak == 1 else "days", CORAL),
             ("DONE", str(card.tasks), "task" if card.tasks == 1 else "tasks", TEAL),
             ("NEXT LEVEL", f"{card.to_next:.0%}", "", CREAM))
    for index, (label, value, unit, colour) in enumerate(stats):
        a = x0 + index * (third + gap)
        _tile(draw, (a, first, a + third, second - gap), PANEL, label, SOFT)
        base = second - gap - 24
        font = _fit(draw, value, 60, third - 120 if unit else third - 52, True)
        draw.text((a + 26, base), value, font=font, fill=colour, anchor="ls")
        if unit:
            _text(draw, (a + 38 + draw.textlength(value, font=font), base), unit, 24, 90, SOFT)
        else:
            bar = (a + 26, second - gap - 16, a + third - 26, second - gap - 8)
            draw.rectangle(bar, fill=NIGHT)
            draw.rectangle((bar[0], bar[1], bar[0] + (bar[2] - bar[0]) * card.to_next, bar[3]),
                           fill=GOLD)

    words = card.learned or motto
    _tile(draw, (x0, second, x1, y1), CREAM, "LEARNED" if card.learned else "NOTE TO SELF", INK)
    size = 40
    lines = _wrap(draw, words, _font(size, text=words), width - 52)
    while len(lines) > 2 and size > 24:
        size -= 2
        lines = _wrap(draw, words, _font(size, text=words), width - 52)
    middle_y = (second + 52 + y1 - 12) / 2
    for n, line in enumerate(lines[:2]):
        y = middle_y + (n - (len(lines[:2]) - 1) / 2) * size * 1.35
        draw.text((x0 + 26, y), line, font=_fit(draw, line, size, width - 52, like=words),
                  fill=INK, anchor="lm")


def _chart(draw: ImageDraw.ImageDraw, card: Card, box: tuple) -> None:
    """XP for each recent day, the last one highlighted."""
    x0, y0, x1, y1 = box
    count = len(card.days)
    if not count:
        return
    step = (x1 - x0) / count
    gap = 14 if count <= 7 else 6
    most = max(card.days) or 1
    floor = y1 - 38
    for n, xp in enumerate(card.days):
        a, b = x0 + n * step + gap / 2, x0 + (n + 1) * step - gap / 2
        tall = max(8, (floor - y0) * xp / most)
        colour = GOLD if n == count - 1 else TEAL if xp else PANEL
        draw.rectangle((a, floor - tall, b, floor), fill=colour)
        day = card.end - timedelta(days=count - 1 - n)
        label = f"{day:%a}"[0] if count <= 7 else (
            str(day.day) if (count - 1 - n) % 5 == 0 else "")
        if label:
            draw.text(((a + b) / 2, y1 - 8), label, font=_font(22, True),
                      fill=GOLD if n == count - 1 else SOFT, anchor="ms")


def _header(draw: ImageDraw.ImageDraw, card: Card, x: int, y: int, width: int,
            size: int) -> None:
    """The small line, the headline and who and when; `y` is the top."""
    plain, accent, _ = _headline(card)
    _text(draw, (x, y + 26), "D E V Q U E S T", 30, width, GOLD, True)
    base = y + 40 + size
    font = _fit(draw, plain + accent, size, width, True)
    draw.text((x, base), plain, font=font, fill=CREAM, anchor="ls")
    draw.text((x + draw.textlength(plain, font=font), base), accent, font=font, fill=GOLD,
              anchor="ls")
    span = f"{card.end:%d %B %Y}" if card.period == "day" else (
        f"{card.start:%d %b} to {card.end:%d %b %Y}")
    who = f"{card.name}   ·   {span}" if card.name else span
    _text(draw, (x, base + 56), who, 30, width, SOFT)


def render(card: Card, path: Path, shape: str = "square") -> None:
    width, height = SHAPES[shape]
    party = bool(card.total) and card.done >= card.total
    header = {"square": (40, 40, 800, 250), "story": (50, 130, 1030, 390),
              "wide": (60, 70, 800, 300)}[shape]
    chart = {"square": (40, 870, 1040, 1070), "story": (50, 1340, 1030, 1610),
             "wide": (60, 770, 800, 1010)}[shape]
    image = _backdrop(width, height, card.end.toordinal(), party, (header, chart))
    draw = ImageDraw.Draw(image)
    flag = _blend(MEDAL_COLOURS[card.medal][0], CREAM, 0.2)
    motto = _headline(card)[2]

    if shape == "square":
        _header(draw, card, 60, 52, 700, 88)
        _pip(draw, 806, 62, 12, flag)
        _tiles(draw, card, (60, 268, 1010, 848), motto)
        _chart(draw, card, (60, 892, 1020, 1052))
    elif shape == "story":
        _header(draw, card, 70, 150, 930, 120)
        _tiles(draw, card, (70, 460, 1000, 1300), motto)
        _chart(draw, card, (70, 1360, 1010, 1600))
        _pip(draw, 470, 1650, 14, flag)
    else:
        _header(draw, card, 80, 90, 700, 100)
        _pip(draw, 250, 370, 24, flag)
        _chart(draw, card, (80, 790, 780, 1000))
        _tiles(draw, card, (860, 80, 1830, 990), motto)

    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, "PNG")


def target(card: Card, shape: str = "square") -> Path:
    suffix = "" if shape == "square" else f"-{shape}"
    return paths.home() / "cards" / f"devquest-{card.period}-{card.end}{suffix}.png"


def save_all(card: Card) -> list[Path]:
    """Every shape, the square first."""
    found = []
    for shape in SHAPES:
        found.append(target(card, shape))
        render(card, found[-1], shape)
    return found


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

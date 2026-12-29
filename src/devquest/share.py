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

INK, NIGHT = (16, 9, 38), (28, 14, 62)
CYAN, PINK, SUN = (78, 232, 244), (255, 92, 160), (255, 205, 84)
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
    """The big words and the line under the picture."""
    if card.period == "day" and card.total:
        if card.done >= card.total:
            return "QUEST COMPLETE!", "Every quest beaten. See you tomorrow."
        return "ALMOST THERE!", "The last quest is waiting."
    return {"day": "TODAY'S QUEST", "week": "MY WEEK", "month": "MY MONTH"}[card.period], \
        "One quest at a time."


def _scene(draw: ImageDraw.ImageDraw, seed: int) -> None:
    """A dusk sky, a striped sun, two mountain ranges and a glowing grid floor."""
    horizon = 690
    for y in range(horizon):
        mix = y / horizon
        colour = _blend(NIGHT, (112, 40, 130), mix * 1.6) if mix < 0.6 else \
            _blend((110, 40, 130), (255, 122, 110), (mix - 0.6) / 0.4)
        draw.line([(0, y), (SIZE, y)], fill=colour)
    stars = random.Random(seed)  # the same day draws the same sky
    for _ in range(130):
        x, y = stars.randrange(50, SIZE - 50), stars.randrange(50, 380)
        r = stars.choice((1, 2, 2, 3))
        draw.ellipse((x - r, y - r, x + r, y + r), fill=(255, 246, 214))
    for y in range(300, 700):
        half = math.sqrt(max(0, 250 ** 2 - (y - 550) ** 2))
        stripe = y > 520 and (y - 520) % 34 < (y - 520) // 18 + 4
        if half and not stripe:
            draw.line([(540 - half, y), (540 + half, y)],
                      fill=_blend(SUN, PINK, (y - 300) / 390))
    for colour, peaks in (((74, 30, 112), [(0, 600), (150, 500), (300, 640), (380, 690)]),
                          ((74, 30, 112), [(700, 690), (830, 540), (960, 620), (1080, 520)]),
                          ((44, 18, 80), [(0, 650), (90, 590), (240, 690)]),
                          ((44, 18, 80), [(830, 690), (980, 580), (1080, 650)])):
        draw.polygon([(peaks[0][0], horizon), *peaks, (peaks[-1][0], horizon)], fill=colour)
    draw.rectangle((0, horizon, SIZE, SIZE), fill=INK)
    for step in range(9):
        y = horizon + round((step / 8) ** 1.8 * 390)
        draw.line([(0, y), (SIZE, y)], fill=(98, 42, 140), width=2)
    for x in range(-1400, 2500, 180):
        draw.line([(540 + (x - 540) * 0.18, horizon), (x, SIZE)], fill=(98, 42, 140), width=2)
    draw.line([(0, horizon), (SIZE, horizon)], fill=CYAN, width=4)


def _pip(draw: ImageDraw.ImageDraw, x: int, y: int, cell: int, flag: tuple) -> None:
    """Pip standing with a flag in the medal's colour; (x, y) is the top left."""
    colours = {"C": CYAN, "W": (244, 250, 255), "K": INK, "Y": SUN}
    pole = x + 14 * cell + 6
    draw.rectangle((pole - 6, y + cell, pole + 6, y + 14 * cell), fill=(236, 226, 200))
    draw.polygon([(pole + 6, y + cell), (pole + 130, y + 2.6 * cell), (pole + 6, y + 5 * cell)],
                 fill=flag, outline=INK, width=5)
    for shadow in (True, False):
        for row, line in enumerate(PIP):
            for column, key in enumerate(line):
                if key == ".":
                    continue
                left, top = x + column * cell, y + row * cell
                if shadow:
                    draw.rectangle((left + 10, top + 10, left + cell + 9, top + cell + 9), fill=INK)
                else:
                    draw.rectangle((left, top, left + cell - 1, top + cell - 1), fill=colours[key])


def _badge(draw: ImageDraw.ImageDraw, x: int, y: int, label: str, value: str,
           light: tuple) -> None:
    """A twelve-pointed seal with a number in it."""
    points = []
    for i in range(24):
        radius = 112 if i % 2 == 0 else 94
        angle = math.pi * i / 12 - math.pi / 2
        points.append((x + radius * math.cos(angle), y + radius * math.sin(angle)))
    draw.polygon([(a + 8, b + 8) for a, b in points], fill=INK)
    draw.polygon(points, fill=light)
    draw.ellipse((x - 76, y - 76, x + 76, y + 76), fill=NIGHT)
    draw.text((x, y - 34), label, font=_font(24, True), fill=light, anchor="mm")
    draw.text((x, y + 16), value, font=_fit(draw, value, 62, 130, True), fill=WHITE, anchor="mm")


def _shout(draw: ImageDraw.ImageDraw, y: int, text: str, size: int, fill: tuple) -> None:
    """Big lettering with an outline and a hard drop shadow."""
    font = _fit(draw, text, size, 930, True)
    draw.text((546, y + 8), text, font=font, fill=PINK, anchor="mm", stroke_width=7,
              stroke_fill=INK)
    draw.text((540, y), text, font=font, fill=fill, anchor="mm", stroke_width=7, stroke_fill=INK)


def render(card: Card, path: Path) -> None:
    image = Image.new("RGB", (SIZE, SIZE))
    draw = ImageDraw.Draw(image)
    light, _ = MEDAL_COLOURS[card.medal]
    _scene(draw, card.end.toordinal())
    headline, motto = _headline(card)

    draw.text((540, 82), "D E V Q U E S T", font=_font(34, True), fill=CYAN, anchor="mm")
    _shout(draw, 168, headline, 100, SUN)
    span = f"{card.end:%d %b %Y}" if card.period == "day" else (
        f"{card.start:%d %b} - {card.end:%d %b %Y}")
    who = f"{card.name}  |  {span}" if card.name else span
    draw.text((540, 260), who, font=_fit(draw, who, 34, 900, True), fill=WHITE, anchor="mm",
              stroke_width=3, stroke_fill=INK)

    _pip(draw, 540 - 7 * 24, 350, 24, light)
    _badge(draw, 180, 470, "LEVEL", str(card.level), light)
    _badge(draw, 900, 610, "STREAK", str(card.streak), PINK)
    draw.text((180, 608), card.medal.upper(), font=_font(32, True), fill=light, anchor="mm",
              stroke_width=4, stroke_fill=INK)

    if card.total:  # one block for each of today's quests
        shown = min(card.total, 10)
        width = (600 - 14 * (shown - 1)) / shown
        for n in range(shown):
            left = 240 + n * (width + 14)
            draw.rounded_rectangle((left, 722, left + width, 766), radius=8,
                                   fill=CYAN if n < card.done else (62, 40, 100),
                                   outline=INK, width=4)
        count = f"{card.done} of {card.total} quests"
        draw.text((540, 800), count, font=_font(30, True), fill=WHITE, anchor="mm")

    stats = ((f"+{card.xp}", "XP EARNED"), (str(card.tasks), "TASKS DONE"),
             (str(card.streak), "DAY STREAK"))
    top = 832 if card.total else 750
    for index, (value, label) in enumerate(stats):
        x = 220 + index * 320
        draw.rounded_rectangle((x - 137, top + 8, x + 153, top + 138), radius=20, fill=INK)
        draw.rounded_rectangle((x - 145, top, x + 145, top + 130), radius=20, fill=NIGHT,
                               outline=CYAN, width=4)
        draw.text((x, top + 50), value, font=_fit(draw, value, 62, 250, True), fill=WHITE,
                  anchor="mm")
        draw.text((x, top + 102), label, font=_font(23, True), fill=CYAN, anchor="mm")

    words = f"Learned: {card.learned}" if card.learned else motto
    lines = _wrap(draw, words, _font(30, True), 940)[:2]
    for n, text in enumerate(lines):
        draw.text((540, 1014 - (len(lines) - 1 - n) * 36), text,
                  font=_fit(draw, text, 30, 960, True), fill=SUN, anchor="mm",
                  stroke_width=3, stroke_fill=INK)
    draw.rounded_rectangle((18, 18, SIZE - 18, SIZE - 18), radius=34, outline=light, width=8)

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

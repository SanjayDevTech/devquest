"""Share cards: a 1080 x 1080 image and a caption to post yourself. Nothing is sent anywhere.

A card holds only the fields of `Card`, so goals, topics, scores, notes and
paths can't reach the image or the caption.
"""

import math
import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta
from importlib import resources
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import attempts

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
    return Card(period, start, today, attempts.streak(conn, today), xp, progress.level,
                progress.medal, tasks, " ".join(learned.split())[:120], " ".join(name.split())[:40])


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


def _medal(draw: ImageDraw.ImageDraw, x: int, y: int, medal: str, level: int) -> None:
    """A ribbon and a twelve-pointed badge with the level in the middle."""
    light, dark = MEDAL_COLOURS[medal]
    for side in (-1, 1):
        draw.polygon([(x + side * 20, y + 60), (x + side * 105, y + 40),
                      (x + side * 140, y + 205), (x + side * 95, y + 180),
                      (x + side * 62, y + 220)], fill=dark)
    points = []
    for i in range(24):
        radius = 150 if i % 2 == 0 else 128
        angle = math.pi * i / 12 - math.pi / 2
        points.append((x + radius * math.cos(angle), y + radius * math.sin(angle)))
    draw.polygon(points, fill=light)
    draw.ellipse((x - 108, y - 108, x + 108, y + 108), fill=dark)
    draw.ellipse((x - 96, y - 96, x + 96, y + 96), fill=(30, 34, 58))
    draw.text((x, y - 42), "LEVEL", font=_font(30, True), fill=light, anchor="mm")
    draw.text((x, y + 22), str(level), font=_font(92, True), fill=WHITE, anchor="mm")


def render(card: Card, path: Path) -> None:
    image = Image.new("RGB", (SIZE, SIZE))
    draw = ImageDraw.Draw(image)
    top, bottom = (25, 28, 52), (12, 13, 26)
    for y in range(SIZE):
        mix = y / SIZE
        draw.line([(0, y), (SIZE, y)],
                  fill=tuple(round(a + (b - a) * mix) for a, b in zip(top, bottom, strict=True)))
    light, _ = MEDAL_COLOURS[card.medal]
    draw.rounded_rectangle((36, 36, SIZE - 36, SIZE - 36), radius=36, outline=light, width=4)

    draw.text((SIZE / 2, 110), "DEVQUEST", font=_font(44, True), fill=light, anchor="mm")
    title = TITLES[card.period]
    if card.name:
        title = f"{card.name}'s {card.period}"
    draw.text((SIZE / 2, 182), title, font=_fit(draw, title, 62, 900, True), fill=WHITE,
              anchor="mm")
    span = f"{card.end:%d %b %Y}" if card.period == "day" else (
        f"{card.start:%d %b} - {card.end:%d %b %Y}")
    draw.text((SIZE / 2, 250), span, font=_font(30), fill=MUTED, anchor="mm")

    _medal(draw, SIZE // 2, 440, card.medal, card.level)
    draw.text((SIZE / 2, 690), f"{card.medal} medal", font=_font(34, True), fill=light,
              anchor="mm")

    stats = ((str(card.xp), "XP earned"), (str(card.tasks), "tasks completed"),
             (str(card.streak), "day streak"))
    for index, (value, label) in enumerate(stats):
        x = 220 + index * 320
        draw.rounded_rectangle((x - 145, 740, x + 145, 900), radius=24, fill=(34, 39, 68))
        draw.text((x, 800), value, font=_fit(draw, value, 70, 260, True), fill=WHITE, anchor="mm")
        draw.text((x, 866), label, font=_font(27), fill=MUTED, anchor="mm")

    if card.learned:
        font = _font(32)
        lines = _wrap(draw, f"Learned: {card.learned}", font, 920)[:2]
        for index, text in enumerate(lines):
            draw.text((SIZE / 2, 950 + index * 44), text, font=_fit(draw, text, 32, 940),
                      fill=WHITE, anchor="mm")

    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, "PNG")

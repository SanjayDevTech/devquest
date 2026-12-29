"""Share cards: images in three shapes and a caption to post yourself. Nothing is sent anywhere.

A card holds only the fields of `Card`, so goals, topics, scores, notes and
paths can't reach the image or the caption.
"""

import math
import os
import shutil
import sqlite3
import subprocess
import sys
import urllib.parse
from dataclasses import dataclass
from datetime import date, timedelta
from importlib import resources
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import attempts, paths, rules

# Where people get DevQuest, added to every caption.
HOMEPAGE = "https://devquest-claude.pages.dev/"
PERIODS = {"day": 1, "week": 7, "month": 30}
TITLES = {"day": "Today", "week": "My week", "month": "My month"}
# Where a new post opens with the caption filled in. None of these can take a picture from a link,
# so the player pastes it. LinkedIn's address is not one it documents.
POSTS = {
    "LinkedIn": ("https://www.linkedin.com/feed/?shareActive=true&text=", "wide"),
    "X": ("https://x.com/intent/post?text=", "wide"),
    "WhatsApp": ("https://wa.me/?text=", "square"),
}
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

INK, NIGHT, WHITE = (32, 34, 70), (28, 30, 66), (255, 255, 255)
VIOLET, TEAL, DEEP_TEAL = (92, 79, 204), (86, 196, 186), (27, 122, 113)
GOLD, CREAM, MUTED = (255, 200, 87), (255, 244, 220), (112, 114, 146)
PALE, PALE_BAR = (240, 240, 251), (198, 196, 238)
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


def _mask(width: int, height: int, radius: int) -> Image.Image:
    """A rounded rectangle with smooth edges."""
    big = Image.new("L", (width * 4, height * 4))
    ImageDraw.Draw(big).rounded_rectangle((0, 0, width * 4 - 1, height * 4 - 1), radius * 4,
                                          fill=255)
    return big.resize((width, height), Image.Resampling.LANCZOS)


def _gradient(width: int, height: int, first: tuple, last: tuple) -> Image.Image:
    """`first` at the top left, turning into `last` at the bottom right."""
    small = Image.new("RGB", (2, 2), _blend(first, last, 0.5))
    small.putpixel((0, 0), first)
    small.putpixel((1, 1), last)
    return small.resize((width, height), Image.Resampling.BILINEAR)


def _backdrop(width: int, height: int) -> Image.Image:
    """A pale wash of lavender and mint."""
    small = Image.new("RGB", (width // 10, height // 10))
    draw = ImageDraw.Draw(small)
    reach = math.hypot(*small.size) * 0.7
    for y in range(small.height):
        for x in range(small.width):
            lavender = max(0.0, 1 - math.hypot(x, y) / reach)
            mint = max(0.0, 1 - math.hypot(x - small.width, y - small.height) / reach)
            colour = _blend((250, 249, 253), (221, 214, 250), lavender ** 1.3)
            draw.point((x, y), fill=_blend(colour, (206, 240, 233), mint ** 1.2))
    return small.resize((width, height), Image.Resampling.BICUBIC)


def _panel(image: Image.Image, box: tuple, fill, radius: int = 28) -> None:
    """A rounded tile floating on a soft shadow. `fill` is a colour or a gradient image."""
    x0, y0, x1, y1 = box
    width, height, spread = x1 - x0, y1 - y0, 60
    shadow = Image.new("L", (width + 2 * spread, height + 2 * spread))
    shadow.paste(46, (spread, spread + 16), _mask(width, height, radius))
    shadow = shadow.filter(ImageFilter.GaussianBlur(22))
    image.paste((64, 58, 128), (x0 - spread, y0 - spread), shadow)
    content = fill if isinstance(fill, Image.Image) else Image.new("RGB", (width, height), fill)
    image.paste(content, (x0, y0), _mask(width, height, radius))


def _pip(draw: ImageDraw.ImageDraw, x: int, y: int, cell: int, body=TEAL, screen=CREAM,
         face=INK, light=GOLD) -> None:
    """Pip in pixels; (x, y) is the top left."""
    colours = {"C": body, "W": screen, "K": face, "Y": light}
    for row, line in enumerate(PIP):
        for column, key in enumerate(line):
            if key != ".":
                left, top = x + column * cell, y + row * cell
                draw.rectangle((left, top, left + cell - 1, top + cell - 1), fill=colours[key])


def _text(draw, xy, text: str, size: int, width: float, fill, bold: bool = False,
          anchor: str = "ls") -> None:
    draw.text(xy, text, font=_fit(draw, text, size, int(width), bold), fill=fill, anchor=anchor)


def _label(draw, x: float, y: float, text: str, fill, size: int = 19,
           width: float = 2000) -> None:
    """Small spaced capitals."""
    spacing = size * 0.14
    font = _font(size, True, text)
    while sum(draw.textlength(c, font=font) + spacing for c in text) > width and size > 11:
        size -= 1
        spacing = size * 0.14
        font = _font(size, True, text)
    for char in text:
        draw.text((x, y), char, font=font, fill=fill, anchor="ls")
        x += draw.textlength(char, font=font) + spacing


def _address(image: Image.Image, right: int | None, left: int, top: int) -> None:
    """Where to get DevQuest, as a pill. Give `right` to line its end up there."""
    draw = ImageDraw.Draw(image)
    host = HOMEPAGE.split("//")[1].strip("/")
    name, rest = host.split(".", 1)
    bold, plain = _font(25, True), _font(25)
    width = int(draw.textlength(name, font=bold) + draw.textlength("." + rest, font=plain)) + 96
    if right is not None:
        left = right - width
    _panel(image, (left, top, left + width, top + 62), WHITE, 31)
    draw = ImageDraw.Draw(image)
    _pip(draw, left + 24, top + 17, 2, VIOLET, WHITE, VIOLET, VIOLET)
    x = left + 66
    draw.text((x, top + 31), name, font=bold, fill=INK, anchor="lm")
    draw.text((x + draw.textlength(name, font=bold), top + 31), "." + rest, font=plain,
              fill=MUTED, anchor="lm")


def _tiles(image: Image.Image, card: Card, box: tuple, motto: str) -> None:
    """The numbers, as a block of tiles filling `box`."""
    x0, y0, x1, y1 = box
    gap, width, height = 18, x1 - x0, y1 - y0
    first, second = y0 + int(height * 0.48), y0 + int(height * 0.73)
    middle = x0 + width // 2
    half = (first - y0 - gap) // 2
    medal = _blend(MEDAL_COLOURS[card.medal][0], CREAM, 0.15)

    # XP, the big one, with Pip faded into its corner
    big_w, big_h = middle - gap // 2 - x0, first - y0
    face = _gradient(big_w, big_h, (112, 98, 222), (38, 146, 150))
    faded = face.copy()
    cell = max(9, big_h // 26)
    _pip(ImageDraw.Draw(faded), big_w - 12 * cell, 24, cell, WHITE, (168, 205, 226), WHITE, WHITE)
    face = Image.blend(face, faded, 0.3)
    _panel(image, (x0, y0, x0 + big_w, first), face)

    left = middle + gap // 2
    _panel(image, (left, y0, x1, y0 + half), NIGHT)
    _panel(image, (left, y0 + half + gap, x1, first), WHITE)
    draw = ImageDraw.Draw(image)
    _label(draw, x0 + 28, y0 + 46, "XP EARNED", (222, 228, 255))
    _text(draw, (x0 + 26, first - 34), f"+{card.xp}", min(146, int(big_h * 0.46)),
          big_w - 56, WHITE, True)

    value = min(52, int(half * 0.42))
    _label(draw, left + 28, y0 + 38, "LEVEL", (168, 170, 205))
    _text(draw, (left + 28, y0 + half - 22), f"{card.level} · {card.medal}", value,
          x1 - left - 56, medal, True)
    top = y0 + half + gap
    span = (card.end - card.start).days + 1
    active = sum(1 for xp in card.days[-span:] if xp > 0)
    if card.total:
        _label(draw, left + 28, top + 38, "QUESTS TODAY", MUTED)
        _text(draw, (left + 28, first - 22), f"{card.done} of {card.total}", value, 220,
              VIOLET, True)
        for n in range(min(card.total, 5)):
            x = x1 - 46 - (min(card.total, 5) - 1 - n) * 36
            draw.ellipse((x - 12, first - 52, x + 12, first - 28),
                         fill=TEAL if n < card.done else PALE)
    else:
        _label(draw, left + 28, top + 38, "ACTIVE DAYS", MUTED)
        _text(draw, (left + 28, first - 22), f"{active} of {span}", value, x1 - left - 56,
              VIOLET, True)

    # Four small ones
    week = sum(1 for xp in card.days[-7:] if xp > 0)
    stats = (("STREAK", f"{card.streak}d"), ("TASKS", str(card.tasks)),
             ("DAYS / WEEK", f"{week}/7"), ("NEXT LEVEL", f"{card.to_next:.0%}"))
    small = (width - 3 * gap) // 4
    for index, (label, number) in enumerate(stats):
        a = x0 + index * (small + gap)
        _panel(image, (a, first + gap, a + small, second), WHITE, 22)
        draw = ImageDraw.Draw(image)
        _label(draw, a + 22, first + gap + 36, label, MUTED, 17, small - 40)
        _text(draw, (a + 22, second - 22), number, min(56, int((second - first) * 0.36)),
              small - 40, VIOLET, True)

    # What was learned
    words = card.learned or motto
    _panel(image, (x0, second + gap, x1, y1), WHITE)
    draw = ImageDraw.Draw(image)
    _label(draw, x0 + 28, second + gap + 40, "LEARNED" if card.learned else "NOTE TO SELF", MUTED)
    size = 36
    lines = _wrap(draw, words, _font(size, text=words), width - 56)
    while len(lines) > 2 and size > 22:
        size -= 2
        lines = _wrap(draw, words, _font(size, text=words), width - 56)
    lines = lines[:2]
    centre = (second + gap + 50 + y1 - 10) / 2
    for n, line in enumerate(lines):
        y = centre + (n - (len(lines) - 1) / 2) * size * 1.3
        draw.text((x0 + 28, y), line, font=_fit(draw, line, size, width - 56, like=words),
                  fill=VIOLET, anchor="lm")


def _chart(image: Image.Image, card: Card, box: tuple) -> None:
    """XP for each recent day, the last one highlighted, and the streak under it."""
    x0, y0, x1, y1 = box
    count = len(card.days)
    if not count:
        return
    draw = ImageDraw.Draw(image)
    step = (x1 - x0) / count
    gap = 18 if count <= 7 else 7
    most = max(card.days) or 1
    floor = y1 - 70
    for n, xp in enumerate(card.days):
        a = round(x0 + n * step + gap / 2)
        wide = round(step - gap)
        tall = max(14, round((floor - y0) * xp / most))
        colour = VIOLET if n == count - 1 else PALE_BAR if xp else (226, 226, 240)
        image.paste(colour, (a, floor - tall), _mask(wide, tall, min(12, wide // 2, tall // 2)))
        day = card.end - timedelta(days=count - 1 - n)
        label = f"{day:%a}"[0] if count <= 7 else (
            str(day.day) if (count - 1 - n) % 5 == 0 else "")
        if label:
            draw.text((a + wide / 2, floor + 30), label, font=_font(19, True),
                      fill=VIOLET if n == count - 1 else MUTED, anchor="ms")
    streak = f"{card.streak}-DAY STREAK" if card.streak else "XP BY DAY"
    length = sum(draw.textlength(c, font=_font(18, True)) + 18 * 0.14 for c in streak)
    _label(draw, (x0 + x1 - length) / 2, y1 - 6, streak, MUTED, 18)


def _header(image: Image.Image, card: Card, x: int, y: int, width: int, size: int) -> None:
    """The small line, the headline and, when given, the name; `y` is the top."""
    draw = ImageDraw.Draw(image)
    plain, accent, _ = _headline(card)
    _pip(draw, x, y + 3, 2, DEEP_TEAL, WHITE, DEEP_TEAL, DEEP_TEAL)
    span = f"{card.end:%d %b %Y}" if card.period == "day" else (
        f"{card.start:%d %b} - {card.end:%d %b}")
    _label(draw, x + 42, y + 24, f"DEVQUEST · {span.upper()}", DEEP_TEAL, 21)
    if card.name:  # "Sam's week.", "Sam's quest complete.", "Sam's day."
        rest = "" if plain == "My " else plain[:1].lower() + plain[1:]
        accent = "day." if accent == "Today." else accent
        plain = f"{card.name}'s {rest}"
    base = y + 46 + size
    font = _fit(draw, plain + accent, size, width, True)
    draw.text((x, base), plain, font=font, fill=INK, anchor="ls")
    draw.text((x + draw.textlength(plain, font=font), base), accent, font=font, fill=VIOLET,
              anchor="ls")


def render(card: Card, path: Path, shape: str = "square") -> None:
    width, height = SHAPES[shape]
    image = _backdrop(width, height)
    motto = _headline(card)[2]

    if shape == "square":
        _address(image, 1020, 0, 34)
        _header(image, card, 60, 66, 960, 76)
        _tiles(image, card, (60, 224, 1020, 844), motto)
        _chart(image, card, (60, 878, 1020, 1056))
    elif shape == "story":
        _header(image, card, 70, 170, 940, 92)
        _tiles(image, card, (70, 390, 1010, 1270), motto)
        _chart(image, card, (70, 1340, 1010, 1640))
        ask = "PLAY IT YOURSELF"
        draw = ImageDraw.Draw(image)
        length = sum(draw.textlength(c, font=_font(22, True)) + 22 * 0.14 for c in ask)
        _label(draw, (width - length) / 2, 1738, ask, MUTED, 22)
        host = HOMEPAGE.split("//")[1].strip("/")
        _address(image, None, int((width - draw.textlength(host, font=_font(25)) - 108) / 2),
                 1766)
    else:
        _header(image, card, 80, 110, 700, 84)
        _chart(image, card, (80, 430, 780, 800))
        _address(image, None, 80, 930)
        _tiles(image, card, (860, 80, 1840, 1000), motto)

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
        elif opener := shutil.which("open" if sys.platform == "darwin" else "xdg-open"):
            subprocess.Popen([opener, str(path)], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        else:
            return False
    except OSError:
        return False
    return True


def post_address(where: str, words: str) -> str:
    return POSTS[where][0] + urllib.parse.quote(words, safe="")


def copy_picture(path: Path) -> bool:
    """Put the picture on the clipboard, ready to paste. False when that can't be done."""
    given = None
    if os.name == "nt":
        # The path goes in a variable, so nothing in it is read as part of the script.
        script = ("Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
                  "$picture = [Drawing.Image]::FromFile($env:DEVQUEST_CARD); "
                  "[Windows.Forms.Clipboard]::SetImage($picture); $picture.Dispose()")
        command = [shutil.which("powershell"), "-NoProfile", "-STA", "-Command", script]
    elif sys.platform == "darwin":
        command = [shutil.which("osascript"), "-e", "on run argv", "-e",
                   "set the clipboard to (read (POSIX file (item 1 of argv)) as «class PNGf»)",
                   "-e", "end run", str(path)]
    elif os.environ.get("WAYLAND_DISPLAY"):
        command = [shutil.which("wl-copy"), "--type", "image/png"]
        given = path.read_bytes()
    elif os.environ.get("DISPLAY"):
        command = [shutil.which("xclip"), "-selection", "clipboard", "-t", "image/png", "-i",
                   str(path)]
    else:
        return False
    if not command[0]:
        return False
    try:
        subprocess.run(command, input=given, stdin=subprocess.DEVNULL if given is None else None,
                       env={**os.environ, "DEVQUEST_CARD": str(path)}, check=True, timeout=30,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return False
    return True

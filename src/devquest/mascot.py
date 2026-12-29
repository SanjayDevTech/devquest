"""Pip, DevQuest's mascot, with the loading and XP bars."""

import time

from rich.console import Group
from rich.live import Live
from rich.table import Table
from rich.text import Text

from . import animate, ui

WIDTH = 40
BLOCK = 10  # length of the moving part of the loading bar

# Each mood is a list of frames; each frame is four lines of equal width.
MOODS = {
    "idle": ["^.^", "-.-"],
    "think": ["o.O", "O.o", "o.o", "-.-"],
    "happy": ["^o^", "^.^"],
    "sad": [";.;", "-.-"],
    "boss": [">.<", "o.o"],
}


def face(mood: str = "idle", frame: int = 0) -> str:
    eyes = MOODS[mood][frame % len(MOODS[mood])]
    antenna = "*" if frame % 2 == 0 else "+"
    arms = "\\[_#_]/" if mood == "happy" else "/[_#_]\\"
    return f"    {antenna}    \n  [ {eyes} ]\n  {arms}\n   d   b "


def with_speech(mood: str, words: str, frame: int = 0) -> Table:
    """Pip on the left, what Pip says beside them."""
    grid = Table.grid(padding=(0, 2))
    grid.add_column(no_wrap=True)
    grid.add_column(vertical="middle")
    grid.add_row(Text(face(mood, frame), style="bold bright_cyan"), Text(words, style="bold"))
    return grid


def _cells(filled: int, start: int, style: str) -> Text:
    """A bar of `WIDTH` cells with `filled` bright ones beginning at `start`."""
    full, empty = ui.symbol("█", "#"), ui.symbol("░", "-")
    text = Text()
    text.append(empty * start, style="bright_black")
    text.append(full * filled, style=style)
    text.append(empty * (WIDTH - start - filled), style="bright_black")
    return text


def xp_bar(fraction: float) -> Text:
    fraction = max(0.0, min(1.0, fraction))
    text = _cells(round(fraction * WIDTH), 0, "bold bright_green")
    text.append(f" {round(fraction * 100):>3}%", style="bold bright_green")
    return text


class Loading:
    """Shown while Claude works: Pip thinking over a bright block that moves to and fro."""

    def __init__(self, words: str, fun: bool = True):
        self.words = words
        self.moving = animate.enabled(fun)
        self.live: Live | None = None

    def __rich__(self) -> Group:
        passed = time.monotonic() - self.started
        travel = WIDTH - BLOCK
        step = int(passed * 30) % (2 * travel)
        start = step if step <= travel else 2 * travel - step
        bar = _cells(BLOCK, start, "bold bright_yellow")
        bar.append(f" {int(passed)}s", style="bold bright_yellow")
        dots = "." * (1 + int(passed * 3) % 3)
        return Group(with_speech("think", self.words + dots, int(passed * 3)),
                     Text("  LOADING ", style="bold black on bright_yellow") + Text(" ") + bar)

    def __enter__(self) -> "Loading":
        self.started = time.monotonic()
        if self.moving:
            self.live = Live(self, console=ui.console(), refresh_per_second=20, transient=True)
            self.live.start()
        else:
            ui.say(f"{self.words}...")
        return self

    def stop(self) -> None:
        if self.live:
            self.live.stop()
            self.live = None

    def __exit__(self, *exc) -> None:
        self.stop()

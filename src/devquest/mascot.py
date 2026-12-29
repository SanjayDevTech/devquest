"""Pip, DevQuest's mascot, with the loading and XP bars."""

import time

from rich.console import Group
from rich.live import Live
from rich.table import Table
from rich.text import Text

from . import animate, stage, ui

WIDTH = 40
BLOCK = 10  # length of the moving part of the loading bar
SHOWN = 5  # how many of the latest steps stay under it

# Each mood is a list of (eyes, mouth) frames. Plain ASCII, so the face lines up everywhere.
MOODS = {
    "idle": [("O   O", "\\___/"), ("-   -", "\\___/")],
    "think": [("o   O", " ... "), ("O   o", " ..  "), ("o   o", " .   "), ("-   -", "     ")],
    "happy": [("^   ^", "\\___/"), ("^   ^", " \\_/ ")],
    "sad": [(";   ;", " ___ "), ("-   -", " ___ ")],
    "boss": [(">   <", "vvvvv"), ("o   o", "vvvvv")],
}
allowed = True  # set from the plan's `fun`
BODY = "bold bright_cyan"
SCREEN = "bold black on bright_white"  # a lit screen, so the face stands out


def face(mood: str = "idle", frame: int = 0, arms: tuple[str, str] = (" ", " "),
         hop: bool = False) -> Text:
    """Pip: a little robot, eleven wide. Six lines, one of them room to hop into.

    `arms` are the characters beside the mouth line: left, right.
    """
    eyes, mouth = MOODS[mood][frame % len(MOODS[mood])]
    light = ui.symbol("█", "o") if frame % 2 == 0 else ui.symbol("▄", "*")
    block, top, low = ui.symbol("█", "#"), ui.symbol("▄", "_"), ui.symbol("▀", "-")
    pip = Text("" if hop else "\n")
    pip.append(f"     {light}     \n", style="bold bright_yellow")
    pip.append(f" {top * 4}{block}{top * 4} \n", style=BODY)
    for inside, (left, right) in ((eyes, (" ", " ")), (mouth, arms)):
        pip.append(f"{left}{block}", style=BODY)
        pip.append(f" {inside} ", style=SCREEN)
        pip.append(f"{block}{right}\n", style=BODY)
    pip.append(f" {low * 2}{block}{low * 3}{block}{low * 2} ", style=BODY)
    if hop:
        pip.append("\n           ")
    return pip


def with_speech(mood: str, words: str, frame: int = 0, **pose) -> Table:
    """Pip on the left, what Pip says beside them."""
    grid = Table.grid(padding=(0, 2))
    grid.add_column(no_wrap=True)
    grid.add_column(vertical="middle")
    grid.add_row(face(mood, frame, **pose), Text(words, style="bold"))
    return grid


def pose(mood: str, step: int) -> dict:
    """What Pip's body does at one step of a move."""
    odd = step % 2 == 1
    if mood == "happy":  # jumps with both arms up
        return {"arms": ("\\", "/") if odd else ("/", "\\"), "hop": odd}
    if mood == "sad":
        return {"arms": ("/", "\\")}
    if mood == "boss":  # stamps
        return {"arms": (">", "<") if odd else (" ", " "), "hop": step % 4 == 1}
    return {"arms": (" ", "/" if odd else "-")}  # waves


def perform(mood: str, words: str, fun: bool = True, seconds: float = 0.9) -> None:
    """Pip moves while the words type out, then stands still. Any key skips."""
    console = ui.console()
    if not animate.enabled(fun and allowed):
        console.print(with_speech(mood, words))
        return

    def frame(done: float) -> Table:
        if done >= 1:
            return with_speech(mood, words)
        step = int(done * 7)
        typed = words[:int(len(words) * min(1.0, done * 1.4))]
        return with_speech(mood, typed, step, **pose(mood, step))

    with animate.Keys() as keys:
        animate._play(keys, seconds, frame)


def _cells(filled: int, start: int, style: str) -> Text:
    """A bar of `WIDTH` cells with `filled` bright ones beginning at `start`."""
    full, empty = ui.symbol("█", "#"), ui.symbol("░", "-")
    text = Text()
    text.append(empty * start, style="bright_black")
    text.append(full * filled, style=style)
    text.append(empty * (WIDTH - start - filled), style="bright_black")
    return text


def _comet(start: int, forward: bool) -> Text:
    """A thin track with a bright streak on it, fading behind the way it moves."""
    line, track = ui.symbol("━", "="), ui.symbol("─", "-")
    third = BLOCK // 3
    tail = [("blue", third), ("cyan", third), ("bold bright_cyan", BLOCK - 2 * third)]
    text = Text(track * start, style="bright_black")
    for style, length in tail if forward else reversed(tail):
        text.append(line * length, style=style)
    text.append(track * (WIDTH - start - BLOCK), style="bright_black")
    return text


def xp_bar(fraction: float) -> Text:
    fraction = max(0.0, min(1.0, fraction))
    text = _cells(round(fraction * WIDTH), 0, "bold bright_green")
    text.append(f" {round(fraction * 100):>3}%", style="bold bright_green")
    return text


class Loading:
    """Shown while Claude works: Pip thinking over a streak of light that moves to and fro."""

    def __init__(self, words: str, fun: bool = True):
        self.words = words
        self.moving = animate.enabled(fun)
        self.live: Live | None = None
        self.staged = False
        self.steps: list[str] = []

    def step(self, words: str) -> None:
        """Note what is being done now. Where nothing moves, it is printed instead."""
        if self.steps and self.steps[-1] == words:
            return
        self.steps.append(words)
        if not self.moving:
            ui.say(f"  {words}", style="bright_black")

    def _done(self) -> list[Text]:
        hidden = max(0, len(self.steps) - SHOWN)
        lines = [Text(f"  {hidden} earlier", style="bright_black")] if hidden else []
        shown = self.steps[hidden:]
        for number, words in enumerate(shown, 1):
            now = number == len(shown)
            mark = ui.symbol("▸", ">") if now else ui.symbol("✔", "-")
            lines.append(Text(f"  {mark} {words}", style="bold" if now else "bright_black",
                              no_wrap=True, overflow="ellipsis"))
        return lines

    def __rich__(self) -> Group:
        passed = time.monotonic() - self.started
        travel = WIDTH - BLOCK
        step = int(passed * 30) % (2 * travel)
        forward = step <= travel
        bar = _comet(step if forward else 2 * travel - step, forward)
        bar.append(f" {int(passed)}s", style="bold bright_cyan")
        dots = "." * (1 + int(passed * 3) % 3)
        return Group(with_speech("think", self.words + dots, int(passed * 3)),
                     Text("  ") + bar,
                     *self._done())

    def __enter__(self) -> "Loading":
        self.started = time.monotonic()
        if self.moving and stage.active:
            self.staged = True
            stage.active.live(self)
        elif self.moving:
            self.live = Live(self, console=ui.console(), refresh_per_second=20, transient=True)
            self.live.start()
        else:
            ui.say(f"{self.words}...")
        return self

    def stop(self) -> None:
        if self.staged and stage.active:
            self.staged = False
            stage.active.live(None)
        if self.live:
            self.live.stop()
            self.live = None

    def __exit__(self, *exc) -> None:
        self.stop()

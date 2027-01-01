"""Short celebrations. Any key skips them, and they never wait for anything."""

import os
import sys
import time
from collections.abc import Callable

from rich.console import RenderableType
from rich.live import Live
from rich.text import Text

from . import stage, ui

FRAME = 0.04
# A whole level-up, medal and streak together stays under 2 seconds; without one, under 1.
BAR_SECONDS = 0.45
STREAK_SECONDS = 0.35
LEVEL_SECONDS = 0.55
MEDAL_SECONDS = 0.45
STREAK_MILESTONES = (7, 30, 100)


def enabled(fun: bool) -> bool:
    """Off for `fun = false`, `NO_COLOR` and output that isn't a terminal."""
    return fun and "NO_COLOR" not in os.environ and sys.stdout.isatty()


class Keys:
    """Notices a key press without blocking, on Windows and Linux."""

    def __enter__(self) -> "Keys":
        self.skipped = False
        self.restore = None
        self.presses = stage.active.presses if stage.active else None
        if self.presses is None and os.name != "nt" and sys.stdin.isatty():
            import termios
            import tty

            fd = sys.stdin.fileno()
            old = termios.tcgetattr(fd)
            tty.setcbreak(fd)
            self.restore = lambda: termios.tcsetattr(fd, termios.TCSADRAIN, old)
        return self

    def __exit__(self, *exc) -> None:
        if self.restore:
            self.restore()

    def pressed(self) -> bool:
        if stage.active:
            self.skipped = self.skipped or stage.active.presses != self.presses
            return self.skipped
        if self.skipped or not sys.stdin.isatty():
            return self.skipped
        if os.name == "nt":
            import msvcrt

            while msvcrt.kbhit():
                msvcrt.getwch()
                self.skipped = True
        else:
            import select

            if select.select([sys.stdin], [], [], 0)[0]:
                os.read(sys.stdin.fileno(), 1024)
                self.skipped = True
        return self.skipped


def _play(keys: Keys, seconds: float, frame: Callable[[float], RenderableType]) -> None:
    """Draw `frame(0..1)` for up to `seconds`, always ending on the last one."""
    if stage.active:
        with stage.active.animation():
            start = time.monotonic()
            while not keys.pressed() and (done := (time.monotonic() - start) / seconds) < 1:
                stage.active.live(frame(done))
                time.sleep(FRAME)
        ui.console().print(frame(1))
        return
    with Live(frame(0), console=ui.console(), refresh_per_second=30, transient=False) as live:
        start = time.monotonic()
        while not keys.pressed():
            done = (time.monotonic() - start) / seconds
            if done >= 1:
                break
            live.update(frame(done))
            time.sleep(FRAME)
        live.update(frame(1))


def _sparkle(title: str, style: str) -> Callable[[float], Text]:
    stars = ui.symbol("✦✧·", "*+.")

    def frame(done: float) -> Text:
        if done >= 1:
            return Text(f"{stars[0]} {title} {stars[0]}", style=style)
        step = int(done * 20)
        edge = "".join(stars[(step + i) % 3] for i in range(1 + int(done * 8)))
        return Text(f"{edge} {title} {edge[::-1]}", style=style)

    return frame


def finish(old_fraction: float, new_fraction: float, level_up: int | None,
           medal: str | None, streak: int | None) -> None:
    """Fill the XP bar, then celebrate a level, medal or streak milestone."""
    with Keys() as keys:
        def fill(done: float) -> Text:
            start = 0.0 if level_up else old_fraction
            eased = 1 - (1 - done) ** 2
            now = start + (new_fraction - start) * eased
            return Text(ui.bar(now, 40) + f" {round(now * 100):>3}%", style="bold bright_green")

        _play(keys, BAR_SECONDS, fill)
        if level_up:
            _play(keys, LEVEL_SECONDS, _sparkle(f"LEVEL {level_up}", "bold green"))
        if medal:
            _play(keys, MEDAL_SECONDS, _sparkle(f"{medal.upper()} MEDAL", "bold yellow"))
        if streak:
            _play(keys, STREAK_SECONDS, _sparkle(f"{streak}-DAY STREAK", "bold magenta"))

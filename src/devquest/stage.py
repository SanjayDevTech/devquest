"""The fullscreen display: one screen, with the conversation scrolling inside it.

A `prompt_toolkit` application owns the terminal on the main thread. The game runs unchanged
in one worker thread: it adds Rich renderables to the page and waits when it needs an answer.
"""

import asyncio
import base64
import io
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from contextlib import contextmanager
from typing import Any

from prompt_toolkit.application import Application
from prompt_toolkit.buffer import Buffer
from prompt_toolkit.data_structures import Point
from prompt_toolkit.filters import Condition
from prompt_toolkit.formatted_text import ANSI, split_lines, to_formatted_text
from prompt_toolkit.key_binding import KeyBindings, KeyBindingsBase, merge_key_bindings
from prompt_toolkit.keys import Keys
from prompt_toolkit.layout import (
    ConditionalContainer,
    DynamicContainer,
    Float,
    FloatContainer,
    HSplit,
    Layout,
    Window,
)
from prompt_toolkit.layout.controls import (
    BufferControl,
    FormattedTextControl,
    UIContent,
    UIControl,
)
from prompt_toolkit.layout.dimension import Dimension
from prompt_toolkit.layout.menus import CompletionsMenu
from prompt_toolkit.layout.processors import (
    AfterInput,
    BeforeInput,
    ConditionalProcessor,
    Processor,
)
from prompt_toolkit.mouse_events import MouseButton, MouseEventType
from prompt_toolkit.output.defaults import create_output
from prompt_toolkit.styles import Style
from rich.console import Console
from rich.markdown import Markdown

from . import db, paths, update
from .keys import newline_keys

SHORTCUTS = "1234567890abcdefghijklmnopqrstuvwxyz"  # the menu keys questionary used
WHEEL = 3  # lines for one step of the mouse wheel
EDGE_WAIT = 0.35  # resting on the first or last line this long, a drag starts to scroll
PAST_WAIT = 0.05  # past the page it starts at once
EDGE_STEP = 0.08  # seconds for each further line
CLICK_AGAIN = 0.4  # seconds within which another click on the same spot counts up
_NOT_TYPED = (Keys.Vt100MouseEvent, Keys.WindowsMouseEvent, Keys.CPRResponse)
_OSC = re.compile(r"\x1b\][^\x07\x1b]*(\x07|\x1b\\)")  # link codes would show as junk
STYLE = Style.from_dict({
    "bar": "reverse",
    "latest": "bold ansiyellow",
    "label": "bold ansibrightgreen",
    "quiet": "ansibrightblack",
    "question": "bold",
    "selected": "bold ansibrightcyan",
})

active: "Stage | None" = None


SCREENS = ("full", "plain")


def choice() -> str:
    """The display asked for: this run's variable, then the saved setting, then full."""
    asked = os.environ.get("DEVQUEST_SCREEN", "").lower()
    if asked in SCREENS:
        return asked
    if not paths.database().exists():
        return "full"
    with db.session() as conn:
        return db.get_meta(conn, "screen", "full")


def wanted() -> bool:
    """Whether the game should take the whole screen."""
    if os.environ.get("TERM") == "dumb" or choice() == "plain":
        return False
    return sys.stdin.isatty() and sys.stdout.isatty()


_titled = False


@contextmanager
def titled():
    """Name the terminal's tab "DevQuest" while it runs, then put the old name back."""
    global _titled
    out = sys.__stdout__
    if _titled or not (out and out.isatty()) or os.environ.get("TERM") == "dumb":
        yield
        return
    _titled = True
    old = None
    if os.name == "nt":  # works in cmd, PowerShell and Windows Terminal
        import ctypes

        kernel = ctypes.windll.kernel32
        old = ctypes.create_unicode_buffer(1024)
        kernel.GetConsoleTitleW(old, len(old))
        kernel.SetConsoleTitleW("DevQuest")
    else:  # save the title, then set it: the usual xterm codes, ignored where unsupported
        out.write("\x1b[22;0t\x1b]0;DevQuest\x07")
        out.flush()
    try:
        yield
    finally:
        _titled = False
        if old is not None:
            kernel.SetConsoleTitleW(old.value)
        else:
            out.write("\x1b[23;0t")
            out.flush()


def show(work: Callable):
    """Run `work` on the fullscreen display where that is possible, else as it is."""
    return run(work) if active or wanted() else work()


def console() -> Console:
    """A Rich console whose output goes to the page."""
    assert active, "only while the screen is up"
    return _PageConsole(active)


@contextmanager
def kept():
    """Bring the page back after something that draws its own screens."""
    if not active:
        yield
        return
    with active.kept():
        yield


def goodbye(words: str) -> None:
    """The line left in the terminal once the screen closes."""
    if active:
        active.farewell = words


def heading(title: str) -> None:
    """What the header says is going on."""
    if active:
        active.title = title
        active.redraw()


def standing(words: str) -> None:
    """Level and streak, on the right of the header."""
    if active:
        active.right = words
        active.redraw()


def footer(words: str) -> None:
    """Model, context and limits, at the bottom."""
    if active:
        active.meter = words
        active.redraw()


def run(work: Callable):
    """Show the screen while `work` runs, then give the terminal back.

    Errors from `work` are raised again here, after the screen has closed. A call from inside
    a running screen just runs `work`.
    """
    global active
    if active:
        return work()
    try:
        screen = Stage(f"DevQuest {update.current()}")
    except Exception as error:  # a terminal that can't do it still gets the game
        print(f"Fullscreen isn't available here ({error}), so this is the plain display.")
        return work()
    active = screen
    try:
        result = screen.run(work)
    finally:
        active = None
        if screen.farewell:
            print(screen.farewell)
    if screen.after:  # work that needs the real terminal, such as an update
        screen.after()
    return result


# --- Programs run while the screen is up ----------------------------------------


def own_group() -> dict:
    """Start options that let `stop` end a program and everything it started."""
    if os.name == "nt":
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {"start_new_session": True}


def stop(process: subprocess.Popen) -> None:
    if os.name == "nt":  # `claude` can be a .cmd file, so its children must go too
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True,
                       check=False)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (OSError, AttributeError):
            pass
    process.kill()


def follow(process: subprocess.Popen):
    """The program's output lines. On the screen, Ctrl+C stops it: KeyboardInterrupt."""
    if not active:
        yield from process.stdout
        return
    lines: queue.Queue = queue.Queue()

    def pump() -> None:
        for line in process.stdout:
            lines.put(line)
        lines.put(None)

    reader = threading.Thread(target=pump, daemon=True)
    reader.start()
    while True:
        if active.interrupted():
            stop(process)
            reader.join(5)
            raise KeyboardInterrupt
        try:
            line = lines.get(timeout=0.1)
        except queue.Empty:
            continue
        if line is None:
            return
        yield line


def captured(args: list[str], cwd, timeout: float) -> subprocess.CompletedProcess:
    """Run a program and keep its output. It gets no keyboard, and Ctrl+C stops it."""
    deadline = time.monotonic() + timeout
    process = subprocess.Popen(args, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, **(own_group() if active else {}))
    while True:
        try:
            output, errors = process.communicate(timeout=0.1)
            return subprocess.CompletedProcess(args, process.returncode, output, errors)
        except subprocess.TimeoutExpired:
            cancelled = bool(active) and active.interrupted()
            if not cancelled and time.monotonic() < deadline:
                continue
            stop(process)
            process.communicate()
            if cancelled:
                raise KeyboardInterrupt from None
            raise subprocess.TimeoutExpired(args, timeout) from None
        except BaseException:
            stop(process)
            raise


class _PageConsole(Console):
    """What `ui.console()` returns while the screen is up."""

    def __init__(self, stage: "Stage"):
        super().__init__(file=io.StringIO(), width=stage.width, highlight=False,
                         force_terminal=True, color_system="standard", legacy_windows=False)
        self.stage = stage

    def print(self, *objects, **how) -> None:
        self.stage.add(objects or ("",), how)

    def clear(self, home: bool = True) -> None:
        self.stage.clear()


# --- Copying ------------------------------------------------------------------


def copy_command() -> list[str] | None:
    """The system's program that puts text on the clipboard, if it has one."""
    if os.name == "nt":
        names = [("clip",)]
    elif sys.platform == "darwin":
        names = [("pbcopy",)]
    else:
        names = [("wl-copy",)] if os.environ.get("WAYLAND_DISPLAY") else []
        if os.environ.get("DISPLAY"):
            names.append(("xclip", "-selection", "clipboard"))
    for name, *options in names:
        if found := shutil.which(name):
            return [found, *options]
    return None


def copy(text: str, output) -> None:
    command = copy_command()
    if command:
        # `clip` reads UTF-16 when it starts with a byte order mark; the others read UTF-8.
        data = text.encode("utf-16" if os.name == "nt" else "utf-8")
        try:
            subprocess.run(command, input=data, check=True, timeout=5, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
            return
        except (OSError, subprocess.SubprocessError):
            pass
    # Ask the terminal itself (OSC 52). This also works over SSH, where the terminal allows it.
    output.write_raw(f"\x1b]52;c;{base64.b64encode(text.encode('utf-8')).decode()}\x07")
    output.flush()


def copy_text(text: str) -> None:
    """Copy from either display."""
    copy(text, active.app.output if active else create_output())


def _marked(line: list, first: int, last: int) -> list:
    """A line with the characters from `first` to `last` shown as selected."""
    found, at = [], 0
    for style, text in line:
        a, b = max(0, first - at), max(0, min(len(text), last + 1 - at))
        if a >= b:
            found.append((style, text))
        else:
            found += [(style, text[:a]), (f"{style} reverse", text[a:b]), (style, text[b:])]
        at += len(text)
    return found


class Question:
    """What the bottom of the screen is asking for."""

    def __init__(self, kind: str, container, focus, keys: KeyBindings | None = None,
                 buffer: Buffer | None = None):
        self.kind, self.container, self.focus = kind, container, focus
        self.keys, self.buffer = keys or KeyBindings(), buffer
        self.reply: queue.Queue | None = None


def _while_dragging(stage: "Stage", event, direction: int) -> bool:
    """A drag that leaves the page: scroll that way, and still copy on release."""
    if not stage._dragging:
        return False
    if event.event_type == MouseEventType.MOUSE_UP or event.button == MouseButton.NONE:
        stage.release()
    elif event.event_type == MouseEventType.MOUSE_MOVE:
        stage.past(direction, event.position.x)
    return True


class _Words(FormattedTextControl):
    """Text above (-1) or below (1) the page."""

    def __init__(self, stage: "Stage", direction: int, *args, **how):
        super().__init__(*args, **how)
        self.stage, self.direction = stage, direction

    def mouse_handler(self, event):
        if _while_dragging(self.stage, event, self.direction):
            return None
        return super().mouse_handler(event)


class _Field(BufferControl):
    """The input line, which a drag from the page may end on."""

    def __init__(self, stage: "Stage", *args, **how):
        super().__init__(*args, **how)
        self.stage = stage

    def mouse_handler(self, event):
        if _while_dragging(self.stage, event, 1):
            return None
        return super().mouse_handler(event)


class _Page(UIControl):
    """The lines of the page that fit, from where the player has scrolled to."""

    def __init__(self, stage: "Stage"):
        self.stage = stage

    def create_content(self, width: int, height: int) -> UIContent:
        lines = self.stage.visible(width, height)
        return UIContent(get_line=lambda number: lines[number], line_count=len(lines),
                         show_cursor=False, cursor_position=Point(0, 0))

    def mouse_handler(self, event):
        kind = event.event_type
        x, y = event.position.x, event.position.y
        if kind == MouseEventType.SCROLL_UP:
            self.stage.scroll(-WHEEL)
        elif kind == MouseEventType.SCROLL_DOWN:
            self.stage.scroll(WHEEL)
        elif kind == MouseEventType.MOUSE_DOWN and event.button == MouseButton.LEFT:
            self.stage.press(y, x)
        elif kind == MouseEventType.MOUSE_MOVE and event.button == MouseButton.LEFT:
            self.stage.drag(y, x)
        elif kind == MouseEventType.MOUSE_UP or (
                kind == MouseEventType.MOUSE_MOVE and self.stage._dragging):
            # A move with no button means it was let go outside the window.
            self.stage.release()
        else:
            return NotImplemented
        return None


class Stage:
    def __init__(self, name: str = "DevQuest"):
        self.name = name
        self.title = self.right = self.meter = ""
        self.farewell = ""
        self.after: Callable | None = None
        self.presses = 0  # keys that skipped an animation
        self._animating = False
        self._blocks: list[list] = []  # each: what was printed, how, and its laid-out lines
        self._slot = None  # one renderable at the end of the page that redraws
        self._lock = threading.RLock()
        self._interrupt = threading.Event()
        self._top: int | None = None  # None follows the newest line
        self._start, self._height, self._total = 0, 1, 0
        self._unseen = 0
        self._anchor: tuple[int, int] | None = None  # where a drag began: line and character
        self._head: tuple[int, int] | None = None
        self._dragging = False
        self._clicks, self._clicked_at = 0, 0.0
        self._spot: tuple[int, int] | None = None  # where the last click landed
        self._span: tuple[int, int] = (0, 0)  # the word or line a second or third click took
        self._pull, self._column = 0, 0  # which way a drag is scrolling, and where it is
        self._timer: asyncio.TimerHandle | None = None
        self._note = ""  # shown in the footer for a moment
        self.loop: asyncio.AbstractEventLoop | None = None
        self.app = self._build()
        self.width = self.app.output.get_size().columns
        self._drawer = Console(file=io.StringIO(), force_terminal=True, color_system="standard",
                               width=self.width, highlight=False, legacy_windows=False)

    # -- running --------------------------------------------------------------

    def run(self, work: Callable):
        outcome: dict = {}

        def worker() -> None:
            try:
                outcome["result"] = work()
            except BaseException as error:  # raised again once the screen is closed
                outcome["error"] = error
            finally:
                self.loop.call_soon_threadsafe(self._close)

        def start() -> None:
            self.loop = asyncio.get_running_loop()
            threading.Thread(target=worker, daemon=True).start()

        self.app.run(pre_run=start)
        if "error" in outcome:
            raise outcome["error"]
        return outcome.get("result")

    def _close(self) -> None:
        if self.app.is_running and not self.app.future.done():
            self.app.exit()

    def redraw(self) -> None:
        self.app.invalidate()

    def tall(self) -> bool:
        """Room for the big title above the home screen."""
        return self.app.output.get_size().rows >= 40

    # -- the page -------------------------------------------------------------

    def add(self, objects: tuple, how: dict) -> None:
        for item in objects:
            if isinstance(item, Markdown):
                item.hyperlinks = False  # show the address as text
        with self._lock:
            self._blocks.append([objects, how, None])
            if self._top is not None:
                self._unseen += 1
        self.redraw()

    def clear(self) -> None:
        with self._lock:
            self._blocks.clear()
            self._slot = self._anchor = self._head = None
            self._top, self._unseen = None, 0
        self.redraw()

    @contextmanager
    def kept(self):
        """Bring the page back after something that draws its own screens."""
        with self._lock:
            before, title = list(self._blocks), self.title
        try:
            yield
        finally:
            with self._lock:
                self._blocks[:] = before
                self._anchor = self._head = None
                self._top, self._unseen = None, 0
                self.title = title
            self.redraw()

    def live(self, renderable) -> None:
        """Show something that moves at the end of the page, or None to take it away."""
        started = renderable is not None and self._slot is None
        self._slot = renderable
        if started:
            def tick() -> None:
                while self._slot is not None:
                    self.redraw()
                    time.sleep(0.05)

            threading.Thread(target=tick, daemon=True).start()
        self.redraw()

    @contextmanager
    def animation(self):
        """While this runs, a key press only skips: it is not typed or chosen."""
        self._animating = True
        try:
            yield
        finally:
            self._animating = False
            self.live(None)

    def _lay_out(self, objects: tuple, how: dict) -> list:
        """One block as lines of `(style, text)` fragments, at the current width."""
        self._drawer.width = self.width
        with self._drawer.capture() as captured:
            self._drawer.print(*objects, **{**how, "soft_wrap": False})
        text = _OSC.sub("", captured.get())
        fragments: list = []
        for style, character, *_ in to_formatted_text(ANSI(text)):
            if fragments and fragments[-1][0] == style:
                fragments[-1] = (style, fragments[-1][1] + character)
            else:
                fragments.append((style, character))
        lines = [list(line) for line in split_lines(fragments)]
        if text.endswith("\n"):
            lines.pop()
        return lines

    def lines(self, width: int) -> list:
        with self._lock:
            self.width = width
            found: list = []
            for block in self._blocks:
                if not block[2] or block[2][0] != width:
                    block[2] = (width, self._lay_out(block[0], block[1]))
                found += block[2][1]
            if self._slot is not None:
                found += self._lay_out((self._slot,), {})
            return found

    def visible(self, width: int, height: int) -> list:
        lines = self.lines(width)
        bottom = max(0, len(lines) - height)
        start = bottom if self._top is None else min(self._top, bottom)
        if start >= bottom:
            self._top, self._unseen = None, 0
        self._start, self._height, self._total = start, height, len(lines)
        shown = lines[start:start + height]
        chosen = self._selection()
        if chosen:
            (top, left), (bottom_line, right) = chosen
            for number in range(max(top, start), min(bottom_line + 1, start + len(shown))):
                first = left if number == top else 0
                last = right if number == bottom_line else width
                shown[number - start] = _marked(shown[number - start], first, last)
        return shown

    def scroll(self, by: int) -> None:
        bottom = max(0, self._total - self._height)
        start = max(0, min(bottom, self._start + by))
        self._top = None if start >= bottom else start
        self._start = start
        if self._top is None:
            self._unseen = 0
        self.redraw()

    def latest(self) -> None:
        self._top, self._unseen = None, 0
        self.redraw()

    # -- selecting with the mouse ---------------------------------------------

    def press(self, row: int, column: int) -> None:
        spot, now = (self._start + row, column), time.monotonic()
        again = spot == self._spot and now - self._clicked_at < CLICK_AGAIN
        self._clicks = self._clicks % 3 + 1 if again else 1
        self._spot, self._clicked_at = spot, now
        self._anchor, self._head, self._dragging = spot, None, True
        if self._clicks > 1:
            self._take(*spot)
        self.redraw()

    def _take(self, line: int, column: int) -> None:
        """A second click takes the word under it, a third the whole line."""
        lines = self.lines(self.width)
        words = "".join(text for _, text in lines[line]).rstrip() if line < len(lines) else ""
        spans = [(0, len(words))] if self._clicks == 3 else [
            found.span() for found in re.finditer(r"\S+", words)]
        for first, end in spans:
            if first <= column < end or (self._clicks == 3 and words):
                self._span = (first, end - 1)
                self._anchor, self._head = (line, first), (line, end - 1)
                return
        self._clicks = 1  # nothing there

    def drag(self, row: int, column: int) -> None:
        if not self._dragging:
            return
        if self._clicks > 1:
            if (self._start + row, column) == self._spot:
                return  # the mouse hasn't moved: keep the word or line
            # Dragging on keeps all of it, whichever way the drag goes.
            line, (first, last) = self._spot[0], self._span
            before = (self._start + row, column) < (line, first)
            self._anchor = (line, last if before else first)
        self._head, self._column = (self._start + row, column), column
        edge = -1 if row <= 0 else 1 if row >= self._height - 1 else 0
        self._scroll_towards(edge, EDGE_WAIT)
        self.redraw()

    def past(self, direction: int, column: int) -> None:
        """The drag is above (-1) or below (1) the page."""
        self._column = column
        self._reach(direction)
        self._scroll_towards(direction, PAST_WAIT)
        self.redraw()

    def _reach(self, direction: int) -> None:
        """Select up to the first or last line in view."""
        last = min(self._height, self._total - self._start) - 1
        self._head = (self._start + (0 if direction < 0 else last), self._column)

    def _scroll_towards(self, direction: int, wait: float) -> None:
        """Keep scrolling at a steady pace while the drag stays there; 0 stops."""
        if direction == self._pull:
            return  # moving along the edge doesn't speed it up
        if self._timer:
            self._timer.cancel()
        self._pull = direction
        self._timer = self.loop.call_later(wait, self._scroll_on) if direction else None

    def _scroll_on(self) -> None:
        if not self._dragging or not self._pull:
            return
        self.scroll(self._pull)
        self._reach(self._pull)
        self._timer = self.loop.call_later(EDGE_STEP, self._scroll_on)

    def release(self) -> None:
        if not self._dragging:
            return
        self._dragging = False
        self._scroll_towards(0, 0)
        text = self.selected()
        if text:
            copy(text, self.app.output)
            self._say_for_a_moment("Copied")

    def _selection(self) -> tuple | None:
        if not self._anchor or not self._head:
            return None
        if self._anchor == self._head and self._clicks < 2:  # a word may be one letter
            return None
        return tuple(sorted((self._anchor, self._head)))

    def selected(self) -> str:
        chosen = self._selection()
        if not chosen:
            return ""
        (top, left), (bottom, right) = chosen
        found = ["".join(text for _, text in line) for line in self.lines(self.width)]
        found = found[top:bottom + 1]
        if not found:
            return ""
        found[-1] = found[-1][:right + 1]
        found[0] = found[0][left:]
        return "\n".join(line.rstrip() for line in found)

    def _say_for_a_moment(self, words: str) -> None:
        def over() -> None:
            self._note = ""
            self.redraw()

        self._note = words
        timer = threading.Timer(2, over)
        timer.daemon = True
        timer.start()
        self.redraw()

    # -- asking ---------------------------------------------------------------

    def _ask(self, make: Callable[[], Question]) -> Any:
        """Put a question at the bottom and wait for the player, from the worker thread."""
        reply: queue.Queue = queue.Queue()

        def open_it() -> None:
            question = make()
            question.reply = reply
            self._interrupt.clear()
            self._current = question
            self.app.layout.focus(question.focus)
            self.redraw()

        self.loop.call_soon_threadsafe(open_it)
        answer = reply.get()
        if isinstance(answer, type) and issubclass(answer, BaseException):
            raise answer
        return answer

    def _answer(self, value, echo: tuple | None = None) -> None:
        """Hand the player's answer to the worker, and keep it on the page."""
        question = self._current
        if not question.reply:
            return
        self._current = self._draft
        self.app.layout.focus(self._draft.focus)
        if echo:
            self.add(*echo)
        self.latest()
        question.reply.put(value)

    def text(self, label: str = "you > ", *, completer=None, placeholder=None,
             keys: KeyBindingsBase | None = None, history=None) -> str:
        """One line, or several with a new-line key. Raises KeyboardInterrupt and EOFError."""
        label = label.lstrip("\n")

        def submit(event) -> None:
            buffer = event.current_buffer
            value = buffer.text
            if history:
                buffer.append_to_history()
            echo = ((f"\n{label}{value}",), {"style": "bright_green", "markup": False})
            self._answer(value, echo if value else None)

        def make() -> Question:
            bindings = KeyBindings()
            bindings.add("enter")(submit)

            @bindings.add("c-d", filter=Condition(lambda: not self._current.buffer.text))
            def _end(event) -> None:
                self._answer(EOFError)

            question = self._input(label, completer, placeholder, history,
                                   merge_key_bindings([bindings, keys or newline_keys()]))
            question.buffer.text, self._draft.buffer.text = self._draft.buffer.text, ""
            question.buffer.cursor_position = len(question.buffer.text)
            return question

        return self._ask(make)

    def edit(self, label: str, default: str = "") -> str | None:
        """A small editor where Enter makes a new line. None when left without saving."""

        def make() -> Question:
            bindings = KeyBindings()

            @bindings.add("c-s")
            @bindings.add("escape", "enter")
            def _done(event) -> None:
                self._answer(event.current_buffer.text)

            question = self._input("", None, None, None, bindings, above=label)
            question.kind = "edit"
            question.buffer.text = default
            question.buffer.cursor_position = len(default)
            return question

        try:
            return self._ask(make)
        except KeyboardInterrupt:
            return None

    def choose(self, message: str, choices: list[str]) -> str | None:
        """Arrow keys, the shortcut keys or a click. None for Esc and Ctrl+C."""
        picked = 0

        def answer(number: int) -> None:
            choice = choices[number]
            self._answer(choice, ((f"\n? {message}  {choice}",), {"style": "cyan",
                                                                  "markup": False}))

        def step(by: int) -> None:
            nonlocal picked
            picked = (picked + by) % len(choices)

        def clicked(number: int):
            def handle(event):
                if event.event_type != MouseEventType.MOUSE_UP:
                    return NotImplemented
                answer(number)
                return None

            return handle

        def height() -> Dimension:
            """A third of the window, or half when the page doesn't need the room."""
            rows = self.app.output.get_size().rows
            free = rows - len(self.lines(self.width)) - 3  # header, blank line and footer
            return Dimension(min=1, max=max(3, rows // 3, min(rows // 2, free)))

        def words() -> list:
            more = "  (arrows show more)" if len(choices) + 1 > (height().max or 0) else ""
            found = [("class:question", f"? {message}"), ("class:quiet", more)]
            for number, choice in enumerate(choices):
                key = f"{SHORTCUTS[number]}) " if number < len(SHORTCUTS) else "   "
                style, mark = ("class:selected", " » ") if number == picked else ("", "   ")
                found += [("", "\n"), (style, f"{mark}{key}{choice}", clicked(number))]
            return found

        def make() -> Question:
            bindings = KeyBindings()
            bindings.add("up")(lambda event: step(-1))
            bindings.add("down")(lambda event: step(1))
            bindings.add("enter")(lambda event: answer(picked))
            bindings.add("escape", eager=True)(lambda event: self._answer(None))
            for number, key in enumerate(SHORTCUTS[:len(choices)]):
                def jump(event, number=number) -> None:
                    nonlocal picked
                    picked = number

                bindings.add(key)(jump)
            control = _Words(self, 1, words, focusable=True, show_cursor=False,
                             key_bindings=bindings,
                             get_cursor_position=lambda: Point(0, picked + 1))
            window = Window(control, wrap_lines=True, dont_extend_height=True, height=height)
            return Question("choose", window, window)

        try:
            return self._ask(make)
        except KeyboardInterrupt:
            return None

    def pause(self, message: str = "Press Enter to continue") -> None:
        def make() -> Question:
            bindings = KeyBindings()
            bindings.add("enter")(lambda event: self._answer(None))
            control = _Words(self, 1, [("class:quiet", message)], focusable=True,
                             show_cursor=False, key_bindings=bindings)
            window = Window(control, height=1)
            return Question("pause", window, window)

        try:
            self._ask(make)
        except KeyboardInterrupt:
            pass

    # -- Ctrl+C while the game is busy ----------------------------------------

    def interrupted(self) -> bool:
        """Whether Ctrl+C was pressed while no question was open. Answers yes only once."""
        if not self._interrupt.is_set():
            return False
        self._interrupt.clear()
        return True

    def check(self) -> None:
        if self.interrupted():
            raise KeyboardInterrupt

    def sleep(self, seconds: float) -> None:
        if self._interrupt.wait(seconds):
            self.check()

    # -- layout ---------------------------------------------------------------

    def _half(self) -> Dimension:
        return Dimension(min=1, max=max(3, self.app.output.get_size().rows // 2))

    def _input(self, label: str, completer, placeholder, history, keys: KeyBindingsBase,
               above: str = "") -> Question:
        buffer = Buffer(completer=completer, complete_while_typing=True, history=history,
                        multiline=True)
        processors: list[Processor] = [BeforeInput([("class:label", label)])]
        if placeholder:
            empty = Condition(lambda: not buffer.text)
            processors.append(ConditionalProcessor(AfterInput(placeholder), empty))
        control = _Field(self, buffer, input_processors=processors, key_bindings=keys)
        window = Window(control, wrap_lines=True, dont_extend_height=True, height=self._half)
        container = window
        if above:
            title = Window(_Words(self, 1, [("class:label", above)]), height=1)
            container = HSplit([title, window])
        return Question("text", container, window, buffer=buffer)

    def _header(self) -> list:
        left = f" {self.name}" + (f" · {self.title}" if self.title else "")
        width = self.app.output.get_size().columns
        room = width - len(self.right) - 1
        if len(left) >= room:
            left = left[:max(0, room - 2)] + "…"
        return [("class:bar", left.ljust(room) + self.right + " ")]

    def _footer(self) -> list:
        kind = self._current.kind
        hints = {"choose": "arrows, Enter  Esc back", "edit": "Ctrl+S save  Ctrl+C leave",
                 "pause": "Enter"}.get(kind, "Ctrl+C stop  PgUp/PgDn scroll")
        width = self.app.output.get_size().columns
        left = f" {self._note or self.meter}"
        if len(left) + len(hints) + 2 > width:
            hints = ""  # the model and limits matter more than the key list
        return [("class:quiet", left.ljust(width - len(hints) - 1)[:width - len(hints) - 1]
                 + hints + " ")]

    def _latest_line(self) -> list:
        def down(event):
            if event.event_type != MouseEventType.MOUSE_UP:
                return NotImplemented
            self.latest()
            return None

        words = "Jump to the latest (Ctrl+End)"
        if self._unseen:
            words += f" · {self._unseen} new"
        width = self.app.output.get_size().columns
        return [("", " " * max(0, (width - len(words)) // 2)), ("class:latest", words, down)]

    def _build(self) -> Application:
        idle = KeyBindings()
        idle.add("enter")(lambda event: None)  # keep what was typed until it is asked for
        self._draft = self._input("> ", None, None, None, idle)
        self._current = self._draft

        keys = KeyBindings()

        @keys.add("c-c", eager=True)
        def _stop(event) -> None:
            if self._animating:
                self.presses += 1
            elif self._current.reply:
                self._answer(KeyboardInterrupt)
            else:
                self._interrupt.set()

        keys.add("pageup", eager=True)(lambda event: self.scroll(-max(1, self._height // 2)))
        keys.add("pagedown", eager=True)(lambda event: self.scroll(max(1, self._height // 2)))
        keys.add("c-end", eager=True)(lambda event: self.latest())

        @keys.add("c-home", eager=True)
        def _first(event) -> None:
            self.scroll(-self._total)

        @keys.add(Keys.Any, eager=True, filter=Condition(lambda: self._animating))
        def _skip(event) -> None:
            if event.key_sequence[0].key not in _NOT_TYPED:
                self.presses += 1

        scrolled = Condition(lambda: self._top is not None)
        body = HSplit([
            Window(_Words(self, -1, self._header), height=1),
            Window(_Page(self), wrap_lines=False),
            ConditionalContainer(Window(_Words(self, 1, self._latest_line), height=1), scrolled),
            Window(_Words(self, 1, ""), height=1),
            DynamicContainer(lambda: self._current.container),
            Window(_Words(self, 1, self._footer), height=1),
        ])
        layout = Layout(
            FloatContainer(body, floats=[Float(xcursor=True, ycursor=True,
                                               content=CompletionsMenu(max_height=8))]),
            focused_element=self._draft.focus)
        return Application(layout=layout, full_screen=True, style=STYLE, mouse_support=True,
                           key_bindings=keys)

"""A new line while typing an answer or a chat message, where Enter sends.

Most terminals send Shift+Enter exactly as Enter, so the system is asked whether Shift is
held. That can't work over SSH or in a Wayland-only terminal; Ctrl+J works everywhere.
"""

import ctypes
import os
import sys

from prompt_toolkit.filters import Condition
from prompt_toolkit.input.ansi_escape_sequences import ANSI_SEQUENCES
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.keys import Keys

NEWLINE_HELP = "Shift+Enter (or Ctrl+J): new line"

# Terminals that can tell Shift+Enter apart send one of these. It is read as Ctrl+J.
for _sequence in ("\x1b[13;2u", "\x1b[27;2;13~"):
    ANSI_SEQUENCES[_sequence] = Keys.ControlJ


def _windows() -> bool:
    return bool(ctypes.windll.user32.GetAsyncKeyState(0x10) & 0x8000)  # 0x10 is Shift


def _mac() -> bool:
    system = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/"
                         "ApplicationServices")
    flags = system.CGEventSourceFlagsState
    flags.argtypes, flags.restype = [ctypes.c_int32], ctypes.c_uint64
    return bool(flags(0) & 0x20000)  # the combined session state, and its Shift flag


def _x11() -> bool:
    if not os.environ.get("DISPLAY"):
        return False
    x11 = ctypes.CDLL("libX11.so.6")
    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    x11.XKeysymToKeycode.restype = ctypes.c_ubyte
    x11.XQueryKeymap.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
    display = x11.XOpenDisplay(None)
    if not display:
        return False
    try:
        pressed = ctypes.create_string_buffer(32)  # one bit for each key
        x11.XQueryKeymap(display, pressed)
        codes = [x11.XKeysymToKeycode(display, key) for key in (0xFFE1, 0xFFE2)]  # both Shifts
        return any(code and pressed.raw[code // 8] & (1 << code % 8) for code in codes)
    finally:
        x11.XCloseDisplay(display)


def shift_held() -> bool:
    ask = _windows if sys.platform == "win32" else _mac if sys.platform == "darwin" else _x11
    try:
        return ask()
    except (OSError, AttributeError):  # no such library: Enter just sends
        return False


def newline_keys() -> KeyBindings:
    keys = KeyBindings()

    @keys.add("enter", filter=Condition(shift_held))
    @keys.add("c-j")
    @keys.add("escape", "c-j")  # how Windows reports Ctrl+J
    @keys.add("escape", "enter")
    def new_line(event) -> None:
        event.current_buffer.insert_text("\n")

    return keys

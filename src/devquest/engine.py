"""Claude Code as the engine behind DevQuest's own screen.

Claude Code runs the agent: its tools, MCP servers, web search, skills and sessions.
This module keeps one `claude -p` process open, passes messages both ways, asks the
player before anything that needs permission, and tracks model and usage.
"""

import json
import os
import queue
import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from . import DevQuestError, db, stage
from .tutor import environment

MODELS = ("haiku", "sonnet", "opus")
# The cheapest model that does each job well.
TASK_MODELS = {
    "review": "haiku", "learned": "haiku", "report": "haiku",
    "concept": "sonnet", "code": "sonnet", "check": "sonnet",
    "duel": "opus", "boss": "opus",
    "plan-talk": "sonnet", "plan": "opus",  # talking it over, then writing the plan file
}
HARD = ("architect", "design", "debug", "refactor", "root cause", "race condition", "deadlock",
        "plan ", "review my", "security", "optimi", "prove", "trade-off", "tradeoff")
EASY = ("hi", "hello", "thanks", "thank you", "what is", "what's", "define", "list ", "show ")
SAVE_LIMITS_ABOVE = 0.8  # weekly use at which opus work moves to sonnet
CALM_MESSAGES = 3  # ordinary chat messages in a row before moving back down to sonnet


def route(text: str) -> str:
    """Which model a free chat message needs, judged from its words. Costs no tokens."""
    low = text.lower()
    if len(text) > 600 or any(word in low for word in HARD):
        return "opus"
    if len(text) < 80 and low.startswith(EASY):
        return "haiku"
    return "sonnet"


def next_model(current: str, wanted: str, calm: int) -> tuple[str, int]:
    """`(model for this message, ordinary messages in a row since opus was needed)`.

    Up at once for harder work. Down from opus only after a few ordinary messages, because
    switching models loses the prompt cache.
    """
    if MODELS.index(wanted) > MODELS.index(current):
        return wanted, 0
    if current != "opus" or wanted == "opus":
        return current, 0
    calm += 1
    return ("sonnet", 0) if calm >= CALM_MESSAGES else (current, calm)


def for_task(task: str) -> str:
    chosen = os.environ.get("DEVQUEST_MODEL") or TASK_MODELS.get(task, "sonnet")
    if chosen == "opus" and Meter.load().weekly() >= SAVE_LIMITS_ABOVE:
        return "sonnet"
    return chosen


class Meter:
    """The model last used, how full its context is, and the plan's usage windows."""

    def __init__(self):
        self.model = ""
        self.context = 0
        self.window = 0
        self.limits: dict = {}

    @classmethod
    def load(cls) -> "Meter":
        meter = cls()
        try:
            with db.session() as conn:
                meter.limits = json.loads(db.get_meta(conn, "usage_limits", "{}"))
        except (DevQuestError, ValueError):
            pass
        return meter

    def see(self, event: dict) -> None:
        """Take what an event says. Sub-agent messages don't count towards the context."""
        kind = event.get("type")
        if kind == "assistant" and not event.get("parent_tool_use_id"):
            message = event.get("message", {})
            usage = message.get("usage", {})
            self.model = message.get("model", self.model)
            self.context = sum(usage.get(key) or 0 for key in (
                "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens",
                "output_tokens"))
        elif kind == "rate_limit_event":
            windows = event.get("rate_limit_info", {}).get("unifiedWindows", {})
            if windows:
                self.limits = windows
                try:
                    with db.session() as conn:
                        db.set_meta(conn, "usage_limits", json.dumps(windows))
                except DevQuestError:
                    pass
        elif kind == "result":
            used = event.get("modelUsage", {}).get(self.model, {})
            self.window = used.get("contextWindow", self.window)

    def _window(self, name: str) -> tuple[float, float]:
        found = self.limits.get(name, {})
        if found.get("resetsAt", 0) < time.time():
            return 0.0, 0.0  # that window has already reset
        return found.get("utilization", 0.0), found["resetsAt"]

    def weekly(self) -> float:
        return self._window("seven_day")[0]

    def limit_parts(self) -> list[str]:
        parts = []
        for name, label, shape in (("five_hour", "5h", "%H:%M"), ("seven_day", "wk", "%a")):
            used, resets = self._window(name)
            if resets:
                when = datetime.fromtimestamp(resets).strftime(shape)
                parts.append(f"{label} {used:.0%} (resets {when})")
        return parts

    def line(self) -> str:
        """Model, context and limits on one short line."""
        parts = [self.model.removeprefix("claude-")] if self.model else []
        if self.context:
            size = f"{self.context / 1000:.0f}k"
            if self.window:
                size += f"/{self.window // 1000}k {self.context / self.window:.0%}"
            parts.append(f"ctx {size}")
        return " | ".join(parts + self.limit_parts())


class Session:
    """One open conversation with every Claude Code capability."""

    def __init__(self, folder: Path, model: str, on_event: Callable[[dict], None],
                 ask: Callable[[dict], dict], extra: list[str] | None = None):
        claude = shutil.which("claude")
        if not claude:
            raise DevQuestError("Claude Code isn't installed, or 'claude' isn't on PATH.")
        self.command = [
            claude, "-p", "--input-format", "stream-json", "--output-format", "stream-json",
            "--verbose", "--include-partial-messages", "--permission-mode", "manual",
            "--permission-prompts", "host", "--permission-prompt-tool", "stdio",
            "--model", model, *(extra or [])]
        self.folder, self.on_event, self.ask = folder, on_event, ask
        self.meter = Meter.load()
        self.model = model
        self.id = ""
        self.commands: list[str] = []
        self.requests = 0
        self.process: subprocess.Popen | None = None

    # -- wire ---------------------------------------------------------------

    def _write(self, message: dict) -> None:
        try:
            self.process.stdin.write(json.dumps(message) + "\n")
            self.process.stdin.flush()
        except (OSError, ValueError, AttributeError):
            raise DevQuestError("Claude Code stopped. Start again with /new.") from None

    def _control(self, **request) -> None:
        self.requests += 1
        self._write({"type": "control_request", "request_id": f"dq{self.requests}",
                     "request": request})

    def _next(self, timeout: float | None = None) -> dict:
        deadline = time.monotonic() + timeout if timeout else None
        while True:
            if stage.active:
                stage.active.check()  # Ctrl+C is a key press there, not a signal
            try:  # short waits, so Ctrl+C is noticed on Windows too
                line = self.lines.get(timeout=0.1)
            except queue.Empty:
                if deadline and time.monotonic() > deadline:
                    raise DevQuestError("Claude Code didn't answer in time.") from None
                continue
            if line is None:
                tail = " ".join(self.noise[-3:])
                raise DevQuestError(f"Claude Code stopped. {tail}\nIf you aren't signed in, run "
                                    "'claude' once and use /login.")
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                self.noise.append(line.strip())

    def start(self) -> None:
        own_group: dict[str, Any] = (  # Ctrl+C must interrupt, not kill
            {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
            else {"start_new_session": True})
        self.process = subprocess.Popen(
            self.command, cwd=self.folder, env=environment(), text=True, encoding="utf-8",
            errors="replace", stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, **own_group)
        self.lines: queue.Queue = queue.Queue()
        self.noise: list[str] = []

        def pump(stream, lines) -> None:
            for line in stream:
                lines.put(line)
            lines.put(None)

        threading.Thread(target=pump, args=(self.process.stdout, self.lines), daemon=True).start()
        self._control(subtype="initialize", hooks=None)
        while True:
            event = self._next(timeout=90)
            if event.get("type") == "control_response":
                found = event.get("response", {}).get("response", {})
                self.commands = [c["name"] for c in found.get("commands", []) if c.get("name")]
                return

    def wait_for_connectors(self, seconds: float = 30) -> None:
        """MCP servers and claude.ai connectors finish connecting after the session starts."""
        deadline = time.monotonic() + seconds
        time.sleep(2)
        while time.monotonic() < deadline:
            self._control(subtype="mcp_status")
            event = self._next(timeout=30)
            while event.get("type") != "control_response":
                event = self._next(timeout=30)
            servers = event.get("response", {}).get("response", {}).get("mcpServers", [])
            if servers and all(s.get("status") != "pending" for s in servers):
                return
            time.sleep(1)

    def close(self) -> None:
        if self.process and self.process.poll() is None:
            try:
                self.process.stdin.close()
                self.process.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                self.process.kill()
        self.process = None

    # -- conversation -------------------------------------------------------

    def set_model(self, model: str) -> None:
        if model != self.model:
            self._control(subtype="set_model", model=model)
            self.model = model

    def set_mode(self, mode: str) -> None:
        self._control(subtype="set_permission_mode", mode=mode)

    def send(self, text: str) -> dict:
        """Send one message and handle everything until Claude has finished answering."""
        self._write({"type": "user", "message": {"role": "user", "content": text}})
        while True:
            try:
                event = self._next()
                kind = event.get("type")
                if kind == "control_request":
                    self._answer(event)
                    continue
                self.meter.see(event)
                if kind == "system" and event.get("subtype") == "init":
                    self.id = event.get("session_id", self.id)
                self.on_event(event)
                if kind == "result":
                    return event
            except KeyboardInterrupt:
                self._control(subtype="interrupt")
                self.on_event({"type": "interrupted"})

    def _answer(self, event: dict) -> None:
        request = event.get("request", {})
        if request.get("subtype") == "can_use_tool":
            body = {"subtype": "success", "request_id": event["request_id"],
                    "response": self.ask(request)}
        else:
            body = {"subtype": "error", "request_id": event["request_id"],
                    "error": "DevQuest doesn't support that request."}
        self._write({"type": "control_response", "response": body})

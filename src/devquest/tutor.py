"""Talk to the user's own Claude Code with `claude -p`, billed to their Claude plan.

API key variables are removed, so it can never bill API credits. Customisations are off, and
so are all tools, except web search and fetch for study lists.
"""

import hashlib
import json
import os
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from . import DevQuestError, paths, stage, steps

# Variables that would switch billing to an API, or tie the call to a parent session.
STRIPPED = ("ANTHROPIC_", "CLAUDECODE", "CLAUDE_CODE_USE_", "CLAUDE_CODE_SESSION",
            "CLAUDE_CODE_CHILD", "CLAUDE_CODE_MESSAGING", "CLAUDE_CODE_ENTRYPOINT")


def environment() -> dict[str, str]:
    kept = {k: v for k, v in os.environ.items() if not k.upper().startswith(STRIPPED)}
    return {**kept, "DEVQUEST_RUNNING": "1"}  # so the reminder stays quiet inside DevQuest


def signed_in() -> bool | None:
    """Whether Claude Code has a signed-in account; None when it can't say. Sends no message."""
    claude = shutil.which("claude")
    if not claude:
        return False
    try:
        done = subprocess.run([claude, "auth", "status", "--json"], env=environment(),
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              stdin=subprocess.DEVNULL, timeout=30, check=False)
        return bool(json.loads(done.stdout)["loggedIn"])  # the account details are not kept
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError):
        return None


class Tutor:
    """One conversation. Each turn resumes the same Claude Code session."""

    def __init__(self, instructions: str, model: str = "sonnet", meter=None,
                 tools: str = ""):
        self.claude = shutil.which("claude")
        if not self.claude:
            raise DevQuestError("Claude Code isn't installed, or 'claude' isn't on PATH.")
        self.folder: Path = paths.home() / "app"
        # One file per set of instructions: a search in the middle of a lesson is another
        # tutor, and must not replace the lesson's.
        name = hashlib.sha256(instructions.encode()).hexdigest()[:12]
        self.prompt_file = self.folder / f"tutor-{name}.md"
        paths.write_text(self.prompt_file, instructions)
        self.session = ""
        self.last_text = ""
        self.model = model
        self.meter = meter
        self.tools = tools
        self.on_step: Callable[[str], None] | None = None  # told what is being done

    def ask(self, message: str, on_text: Callable[[str], None] | None = None,
            schema: dict | None = None) -> dict:
        """Send one message. Streams the reply to `on_text` and returns the final result."""
        if message.startswith("/"):  # or Claude Code would take it for a command of its own
            message = f"The player typed: {message}"
        command = [self.claude, "-p", "--safe-mode", "--tools", self.tools, "--output-format",
                   "stream-json", "--verbose", "--include-partial-messages",
                   "--system-prompt-file", str(self.prompt_file), "--model", self.model]
        if self.tools:
            command += ["--allowedTools", self.tools]
        if self.session:
            command += ["--resume", self.session]
        if schema:
            command += ["--json-schema", json.dumps(schema, separators=(",", ":"))]
        result: dict = {}
        with subprocess.Popen(command, cwd=self.folder, env=environment(), text=True,
                              encoding="utf-8", errors="replace", stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              **(stage.own_group() if stage.active else {})) as process:
            process.stdin.write(message)
            process.stdin.close()
            other: list[str] = []
            for line in stage.follow(process):
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    other.append(line.strip())
                    continue
                if self.meter:
                    self.meter.see(event)
                on_step = getattr(self, "on_step", None)
                for words in steps.read(event) if on_step else []:
                    on_step(words)
                if event.get("type") == "result":
                    result = event
                elif event.get("type") == "stream_event" and on_text:
                    delta = event.get("event", {}).get("delta", {})
                    if delta.get("type") == "text_delta":
                        on_text(delta.get("text", ""))
        if not result or result.get("is_error") or process.returncode:
            reason = result.get("result") or " ".join(other[-3:]) or "no reply"
            raise DevQuestError(f"Claude Code couldn't answer: {reason}\n"
                                "If you aren't signed in, run 'claude' once and use /login.")
        self.session = result.get("session_id", self.session)
        self.last_text = str(result.get("result", ""))
        return result

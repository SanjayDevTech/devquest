"""The arena folder, where `quest play` starts Claude Code with DevQuest's own settings."""

import json
import os
import shutil
import signal
import subprocess
import threading
from importlib import resources
from pathlib import Path

from . import DevQuestError, messages, paths

# Only commands that read. `quest log` can run test commands, so it always asks.
READ_COMMANDS = ("quest stats", "quest today", "quest due", "quest plan show",
                 "quest plan path", "quest topic list", "quest progress", "quest hud")


# Allowed only exactly as written: with more arguments they could write files.
EXACT_COMMANDS = ("quest report", "quest report --json", "quest report --period week",
                  "quest report --period month", "quest report --period all",
                  "quest report --period week --json", "quest report --period month --json",
                  "quest report --period all --json")


def allow_rules() -> list[str]:
    patterns = [f"{command} *" for command in READ_COMMANDS] + list(EXACT_COMMANDS)
    return [f"{tool}({pattern})" for pattern in patterns for tool in ("Bash", "PowerShell")]


def game_settings() -> dict:
    """Spinner texts, tips and the status line."""
    lines = messages.load()
    return {
        "spinnerVerbs": {"mode": "replace", "verbs": lines.get("loading", [])},
        "spinnerTipsOverride": {"tips": lines.get("tip", []), "excludeDefault": False},
        "statusLine": {"type": "command", "command": "quest statusline", "padding": 0},
        "outputStyle": "DevQuest",
    }


def add_dashboard_hook(settings: dict) -> None:
    """Show the dashboard when a session starts, beside any hooks the user added."""
    starts = settings.setdefault("hooks", {}).setdefault("SessionStart", [])
    if "quest hud --hook" not in json.dumps(starts):
        starts.append({"matcher": "startup|clear",
                       "hooks": [{"type": "command", "command": "quest hud --hook"}]})


MCP_PACKAGE = "@jinzcdev/leetcode-mcp-server@1.5.1"  # pinned: newer code isn't run unasked


def _mcp_servers(change) -> None:
    """Edit the arena's .mcp.json, keeping any server the user added."""
    target = paths.arena() / ".mcp.json"
    try:
        config = json.loads(paths.read_text(target)) if target.exists() else {}
        change(config.setdefault("mcpServers", {}))
    except (json.JSONDecodeError, UnicodeDecodeError, AttributeError):
        raise DevQuestError(f"Can't read {target}. Fix or delete it, then try again.") from None
    paths.write_text(target, json.dumps(config, indent=2) + "\n")


def add_leetcode_mcp() -> None:
    """Let Claude use the LeetCode MCP server in the arena.

    It starts through `quest leetcode mcp`, which hands it the saved cookie, so the
    cookie is never written into Claude Code's files.
    """
    server = {"command": "quest", "args": ["leetcode", "mcp"]}
    _mcp_servers(lambda servers: servers.update(leetcode=server))


def has_leetcode_mcp() -> bool:
    try:
        config = json.loads(paths.read_text(paths.arena() / ".mcp.json"))
        return "leetcode" in config["mcpServers"]
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _server(session: str) -> tuple[list[str], dict[str, str]]:
    npx = shutil.which("npx")
    if not npx:
        raise DevQuestError("The LeetCode MCP server needs Node.js 20 or newer (npx).")
    env = os.environ | {"LEETCODE_SITE": "global"}
    if session:
        env["LEETCODE_SESSION"] = session
    return [npx, "-y", MCP_PACKAGE], env


def run_leetcode_mcp(session: str) -> int:
    """Run the server on this process's input and output."""
    command, env = _server(session)
    return subprocess.run(command, env=env, check=False).returncode


def submitted_code(submission: str, session: str, wait: float = 60) -> str:
    """The code of one of the player's own submissions, asked of the MCP server.

    DevQuest talks to the server itself, so the cookie still goes nowhere else.
    """
    command, env = _server(session)
    asks = [
        {"id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "devquest", "version": "1"}}},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/call", "params": {
            "name": "get_problem_submission_report", "arguments": {"id": int(submission)}}},
    ]
    server = subprocess.Popen(command, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, encoding="utf-8", errors="replace",
                              start_new_session=True)
    stop = threading.Timer(wait, _end, [server])
    stop.start()
    try:
        server.stdin.write("".join(json.dumps({"jsonrpc": "2.0", **ask}) + "\n" for ask in asks))
        server.stdin.flush()
        for line in server.stdout:
            try:
                reply = json.loads(line)
                if reply.get("id") != 2:
                    continue
            except (ValueError, AttributeError):
                continue  # a log line
            try:
                code = json.loads(reply["result"]["content"][0]["text"])["detail"]["code"]
            except (ValueError, KeyError, IndexError, TypeError):
                break
            if isinstance(code, str) and code.strip():
                return code
            break
    except OSError:
        pass
    finally:
        stop.cancel()
        _end(server)
    raise DevQuestError("Couldn't read your code from LeetCode. The cookie may have expired: "
                        "quest leetcode session")


def _end(server: subprocess.Popen) -> None:
    """Stop the server, with the programs npx started for it."""
    if server.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(server.pid)], capture_output=True,
                       check=False)
    else:
        os.killpg(server.pid, signal.SIGKILL)
    server.wait()


def remove_leetcode_mcp() -> None:
    if (paths.arena() / ".mcp.json").exists():
        _mcp_servers(lambda servers: servers.pop("leetcode", None))


def ensure() -> Path:
    """Create or refresh the arena. Settings the user added there are kept."""
    folder = paths.arena()
    target = folder / ".claude" / "settings.json"
    settings: dict = {}
    if target.exists():
        try:
            settings = json.loads(paths.read_text(target))
        except (json.JSONDecodeError, UnicodeDecodeError):
            paths.write_text(target.with_suffix(".json.bak"),
                             target.read_text(encoding="utf-8", errors="replace"))
        if not isinstance(settings, dict):
            settings = {}
    permissions = settings.setdefault("permissions", {})
    allow = permissions.setdefault("allow", [])
    allow += [rule for rule in allow_rules() if rule not in allow]
    messages.install_user_file()
    settings.update(game_settings())
    add_dashboard_hook(settings)
    style = resources.files("devquest") / "data" / "output-style.md"
    paths.write_text(folder / ".claude" / "output-styles" / "devquest.md",
                     style.read_text(encoding="utf-8"))
    deny = permissions.setdefault("deny", [])
    deny += [rule for rule in paths.secret_read_rules() if rule not in deny]
    if has_leetcode_mcp():
        add_leetcode_mcp()  # brings an older entry up to date
    paths.write_text(target, json.dumps(settings, indent=2) + "\n")
    return folder

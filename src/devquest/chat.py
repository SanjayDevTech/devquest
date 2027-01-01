"""`quest chat`: DevQuest's own screen for everything Claude Code can do."""

import json
import os
from functools import partial
from pathlib import Path

from prompt_toolkit import PromptSession
from prompt_toolkit.formatted_text import FormattedText
from prompt_toolkit.history import FileHistory
from rich.markdown import Markdown
from rich.markup import escape
from rich.panel import Panel
from rich.text import Text

from . import DevQuestError, arena, db, engine, home, hud, mascot, paths, stage, ui
from .keys import NEWLINE_HELP, newline_keys
from .slash import Slash

COMMANDS = {
    "/help": "this list",
    "/model": "auto, haiku, sonnet or opus",
    "/mode": "ask, edits or plan",
    "/new": "start a fresh conversation",
    "/resume": "continue the last conversation here",
    "/usage": "model, context and limits",
    "/mcp": "connected MCP servers",
    "/tools": "tools Claude has",
    "/game": "open the DevQuest game",
    "/quest-plan": "change your learning plan",
    "/note": "your notes; /note TOPIC goes straight to one",
    "/undo": "remove the last saved entry",
    "/share": "make a share card",
    "/stats": "level, XP, streak and today's quests",
    "/board": "leaderboards, if you want them",
    "/exit": "leave",
}
MODES = {"ask": "default", "edits": "acceptEdits", "plan": "plan"}
VOICE = ("You are running inside DevQuest, a learning game with its own terminal screen. Its "
         "data is managed only by the `quest` command. You are Pip, its mascot: friendly and "
         "brief, but do real work carefully. The player learns by doing: when they are "
         "practising, don't write the solution for them unless they ask you to. "
         "To keep a note for the player: run `quest topic list --json` and use the matching "
         "topic, or a new name. Write the note to a UTF-8 file `note.md` in the data folder "
         "(`quest plan path --json` gives `data_folder`), then run `quest note \"TOPIC\" "
         "--notes-file PATH`, which adds to that topic. To change saved notes, read them with "
         "`quest note \"TOPIC\"`, write the whole new text with its `## date` lines, and add "
         "`--replace`. Keep their words unless they ask you to rewrite. Never save company "
         "code, customer data or internal documents.")


def summarise(name: str, given: dict) -> str:
    """One line saying what a tool is about to do."""
    for key in ("command", "file_path", "pattern", "url", "query", "description", "prompt",
                "skill", "path"):
        if given.get(key):
            return str(given[key]).strip().splitlines()[0][:160]
    return json.dumps(given)[:160]


def change_lines(name: str, given: dict) -> list[tuple[str, str]]:
    """`(mark, line)` pairs previewing what an edit or new file will do."""
    if name == "Edit":
        pairs = [("-", given.get("old_string", "")), ("+", given.get("new_string", ""))]
    elif name == "Write":
        pairs = [("+", given.get("content", ""))]
    else:
        return []
    return [(mark, line) for mark, text in pairs for line in str(text).splitlines()]


class Screen:
    """Draws what the engine reports and asks the player what it may do."""

    def __init__(self):
        self.console = ui.console()
        self.loading: mascot.Loading | None = None
        self.text = ""
        self.stopped = False
        self.tools: list[str] = []
        self.mcp: list[dict] = []
        self.always: set[str] = set()

    def busy(self, words: str = "Pip is thinking") -> None:
        if not self.loading:
            self.loading = mascot.Loading(words)
            self.loading.__enter__()

    def calm(self) -> None:
        if self.loading:
            self.loading.stop()
            self.loading = None

    def flush(self) -> None:
        if self.text.strip():
            self.console.print(Markdown(self.text))
        self.text = ""

    def event(self, event: dict) -> None:
        kind = event.get("type")
        indent = "    " if event.get("parent_tool_use_id") else "  "
        if kind == "system" and event.get("subtype") == "init":
            self.tools = event.get("tools", [])
            self.mcp = event.get("mcp_servers", [])
        elif kind == "stream_event" and not event.get("parent_tool_use_id"):
            delta = event.get("event", {}).get("delta", {})
            if delta.get("type") == "text_delta":
                self.text += delta.get("text", "")
                # Print whole paragraphs, so Markdown can lay them out.
                if "\n\n" in self.text and self.text.count("```") % 2 == 0:
                    done, self.text = self.text.rsplit("\n\n", 1)
                    self.calm()
                    self.console.print(Markdown(done))
                    self.console.print()
        elif kind == "assistant":
            blocks = event.get("message", {}).get("content", [])
            for block in blocks:
                if block.get("type") == "tool_use":
                    self.calm()
                    self.flush()
                    self.tool(block["name"], block.get("input", {}), indent)
                    self.busy("Pip is working")
        elif kind == "user":
            content = event.get("message", {}).get("content", [])
            for block in content if isinstance(content, list) else []:
                if block.get("type") == "tool_result":
                    self.result(block, indent)
        elif kind == "result":
            self.calm()
            self.flush()
            stopped, self.stopped = self.stopped, False
            if event.get("is_error") and not stopped:
                ui.say(str(event.get("result") or "Claude Code reported an error."), style="red")
        elif kind == "interrupted":
            self.stopped = True
            self.calm()
            ui.say("\nStopping...", style="yellow")

    def tool(self, name: str, given: dict, indent: str) -> None:
        if name in ("AskUserQuestion", "ExitPlanMode"):
            return  # shown when answered
        line = Text(indent + ui.symbol("● ", "* "), style="bright_magenta")
        line.append(f"{name} ", style="bold")
        line.append(summarise(name, given), style="dim")
        self.console.print(line)
        if name == "TodoWrite":
            for todo in given.get("todos", []):
                mark = {"completed": "[x]", "in_progress": "[>]"}.get(todo.get("status"), "[ ]")
                ui.say(f"{indent}  {mark} {todo.get('content', '')}")

    def result(self, block: dict, indent: str) -> None:
        content = block.get("content", "")
        if isinstance(content, list):
            content = " ".join(part.get("text", "") for part in content if isinstance(part, dict))
        lines = str(content).strip().splitlines()
        if not lines:
            return
        more = f"  (+{len(lines) - 1} lines)" if len(lines) > 1 else ""
        ui.say(f"{indent}  {lines[0][:150]}{more}",
               style="red" if block.get("is_error") else "bright_black")

    # -- permissions ----------------------------------------------------------

    def permit(self, request: dict) -> dict:
        """Ask the player. Claude Code only calls this for what needs permission."""
        self.calm()
        self.flush()
        name, given = request.get("tool_name", ""), request.get("input", {})
        if name == "AskUserQuestion":
            return self.questions(given)
        if name == "ExitPlanMode":
            self.console.print(Panel(Markdown(given.get("plan", "")), title="Plan"))
            picked = home.choose("Go ahead with this plan?", ["Yes", "No, keep planning"])
            self.busy("Pip is working")
            if picked == "Yes":
                return {"behavior": "allow", "updatedInput": given}
            return {"behavior": "deny", "message": "The player wants to keep planning."}
        allowed = {"behavior": "allow", "updatedInput": given}
        if name in self.always:
            self.busy("Pip is working")
            return allowed
        body = Text()
        body.append(summarise(name, given) if name != "Bash" else given.get("command", ""))
        changes = change_lines(name, given)
        for mark, line in changes[:40]:
            body.append(f"\n{mark} {line}", style="green" if mark == "+" else "red")
        if len(changes) > 40:
            body.append(f"\n... {len(changes) - 40} more lines", style="dim")
        self.console.print(Panel(body, title=f"Pip wants to use {escape(name)}",
                                 border_style="yellow"))
        picked = home.choose("Allow it?", [
            "Yes, once", f"Yes, always allow {name} until I leave", "No",
            "No, and say what to do instead"])
        if picked and picked.startswith("Yes"):
            if "always" in picked:
                self.always.add(name)
            self.busy("Pip is working")
            return allowed
        reason = ""
        if picked and "instead" in picked:
            reason = ui.ask("Do this instead: ")
        self.busy()
        return {"behavior": "deny", "message": reason or "The player said no."}

    def questions(self, given: dict) -> dict:
        answers = {}
        for question in given.get("questions", []):
            labels = [o["label"] for o in question.get("options", [])]
            picked = home.choose(question["question"], [*labels, "Something else"])
            if picked in (None, "Something else"):
                picked = ui.ask("Your answer: ")
            answers[question["question"]] = picked
        self.busy()
        return {"behavior": "allow", "updatedInput": {**given, "answers": answers}}


def trusted(folder: Path) -> bool:
    """A folder's own settings can run programs, so ask once, as Claude Code does."""
    with db.session() as conn:
        known = json.loads(db.get_meta(conn, "trusted_folders", "[]"))
    if str(folder) in known:
        return True
    ui.say(f"Pip will work in: {folder}", style="bold")
    ui.say("Settings, hooks and MCP servers in this folder can run programs on your computer.",
           style="yellow")
    if home.choose("Do you trust this folder?", ["No, leave", "Yes, I trust it"]) != \
            "Yes, I trust it":
        return False
    with db.session() as conn:
        db.set_meta(conn, "trusted_folders", json.dumps([*known, str(folder)]))
    return True


def options(resume: str = "", light: bool = False) -> list[str]:
    secret = {"permissions": {"deny": paths.secret_read_rules()}}
    extra = ["--settings", json.dumps(secret), "--append-system-prompt", VOICE]
    mcp = paths.arena() / ".mcp.json"
    if light:  # your own MCP servers and connectors cost context on every message
        extra += ["--strict-mcp-config"]
    if arena.has_leetcode_mcp():
        extra += ["--mcp-config", str(mcp)]
    if resume:
        extra += ["--resume", resume]
    return extra


def run(light: bool = False) -> None:
    if not home.interactive():
        raise DevQuestError("Chat needs a terminal.")
    inside = stage.active is not None  # opened from the game's menu
    with stage.titled():
        stage.show(lambda: _talk(light, inside))


def _talk(light: bool, inside: bool) -> None:
    folder = Path.cwd().resolve()
    if not trusted(folder):
        return
    screen = Screen()
    chosen = os.environ.get("DEVQUEST_MODEL") or "auto"
    session: engine.Session | None = None
    calm = 0  # ordinary messages since opus was last needed

    def connect(resume: str = "") -> engine.Session:
        model = "sonnet" if chosen == "auto" else chosen
        made = engine.Session(folder, model, screen.event, screen.permit, options(resume, light))
        with mascot.Loading("Pip is waking up"):
            made.start()
        return made

    ui.console().clear()  # Pip at the top, as on every screen
    stage.heading("Chat")
    session = connect()
    listed = dict(COMMANDS)
    for name in session.commands:  # Claude Code's own commands and your skills
        listed.setdefault(f"/{name}", "Claude Code")
    words = Slash(listed, {"/model": ("auto", *engine.MODELS), "/mode": tuple(MODES)})
    history = FileHistory(str(paths.home() / "chat_history"))
    keys = None if stage.active else PromptSession(
        history=history, completer=words, complete_while_typing=True,
        key_bindings=newline_keys())
    ui.console().print(mascot.with_speech(
        "happy", "Ask me anything. I can read and edit files, run commands and search the web."))
    ui.say("/help for commands    Ctrl+C stops a reply    /exit to leave", style="dim")
    ui.say(NEWLINE_HELP, style="dim")
    def toolbar() -> str:
        return f" {session.meter.line() or 'ready'} | model: {chosen} "

    def ask() -> str:
        if stage.active:
            stage.footer(toolbar().strip())
            return stage.active.text("you > ", completer=words, history=history)
        return keys.prompt(FormattedText([("bold ansibrightgreen", "\nyou > ")]),
                           bottom_toolbar=toolbar)

    try:
        while True:
            try:
                text = ask().strip()
            except KeyboardInterrupt:
                continue
            except EOFError:
                break
            if not text:
                continue
            word, _, rest = text.partition(" ")
            if word in ("/exit", "/quit"):
                break
            try:
                if word == "/help":
                    for name, about in COMMANDS.items():
                        ui.say(f"  {name:<10}{about}")
                    ui.say("Claude Code commands and skills such as /compact also work.")
                elif word == "/model":
                    if rest not in ("auto", *engine.MODELS):
                        ui.say("Use: /model auto, haiku, sonnet or opus")
                        continue
                    chosen = rest
                    if chosen != "auto":
                        session.set_model(chosen)
                    ui.say(f"Model: {chosen}")
                elif word == "/mode":
                    if rest not in MODES:
                        ui.say("Use: /mode ask, edits (edit without asking) or plan")
                        continue
                    session.set_mode(MODES[rest])
                    ui.say(f"Mode: {rest}")
                elif word == "/usage":
                    ui.say(session.meter.line() or "Nothing used yet.")
                elif word == "/tools":
                    ui.say(", ".join(screen.tools) or "Send a message first.")
                elif word == "/mcp":
                    for server in screen.mcp:
                        ui.say(f"  {server.get('name')}: {server.get('status')}")
                    if not screen.mcp:
                        ui.say("No MCP servers yet, or send a message first.")
                elif word == "/quest-plan":
                    from . import app

                    with app.keeping_screen():
                        app.plan_command(rest)
                elif word in ("/note", "/undo", "/share"):
                    from . import app

                    action = {"/undo": app.undo_last, "/share": app.share_card,
                              "/note": partial(app.my_notes, rest.strip())}[word]
                    with app.keeping_screen():
                        app._run(action)
                elif word == "/board":
                    from . import app, cli_board

                    with app.keeping_screen():
                        app._run(cli_board.menu)
                elif word == "/stats":
                    from .cli import now

                    with db.session() as conn:
                        ui.say(hud.text(conn, now().date()))
                elif word == "/game":
                    from . import app

                    with stage.kept():
                        app.play()
                    stage.heading("Chat")
                    if stage.active and stage.active.after:
                        ui.say("The update starts when you leave the chat.")
                elif word in ("/new", "/resume"):
                    with db.session() as conn:
                        last = db.get_meta(conn, f"chat:{folder}")
                    session.close()
                    session = connect(last if word == "/resume" else "")
                    ui.say("Continuing your last conversation." if word == "/resume" and last
                           else "New conversation.")
                else:
                    if text.startswith("/") and text.split()[0] not in listed:
                        text = f"I typed: {text}"  # a path or address, not a command
                    if chosen == "auto" and not text.startswith("/"):
                        wanted = engine.route(text)
                        if session.id:
                            wanted, calm = engine.next_model(session.model, wanted, calm)
                        if not session.id or wanted != session.model:
                            session.set_model(wanted)
                    ui.say(f"[{session.model}]", style="bright_black")
                    screen.busy()
                    session.send(text)
                    screen.calm()
                    with db.session() as conn:
                        db.set_meta(conn, f"chat:{folder}", session.id)
                    if not stage.active:  # on the screen, the footer shows it
                        ui.say(session.meter.line(), style="bright_black")
            except DevQuestError as error:
                screen.calm()
                ui.say(str(error), style="red")
            except KeyboardInterrupt:  # Ctrl+C on the screen, outside a reply
                if not stage.active:
                    raise
                screen.calm()
                ui.say("Stopped.", style="yellow")
    finally:
        screen.calm()
        session.close()
    ui.console().print(mascot.with_speech("happy", "Bye!"))
    if not inside:  # the game has its own last line
        stage.goodbye("Bye!")

"""`quest board`, `quest group` and the game's Leaderboards menu."""

import json
import os
import sys
import time
import webbrowser
from datetime import date
from typing import Annotated
from urllib.parse import quote

import typer

from . import DevQuestError, board, db, home, stage, ui

ACTIONS = ("on", "off", "preview", "web", "delete", "private", "global")
PERIODS = {"week": "this week", "last": "last week", "all": "all time"}
Json = Annotated[bool, typer.Option("--json", help="Machine-readable output.")]
Group = Annotated[str, typer.Argument(help="Which group, if you're in more than one.")]

group_app = typer.Typer(help="Groups of friends and their leaderboard: create, join, leave.")


def disclosure() -> str:
    return (
        "Leaderboards are optional. If you turn them on, DevQuest sends the leaderboard server:\n"
        "  - your GitHub username (you sign in on github.com; no permissions are asked for)\n"
        "  - a random id for this computer\n"
        "  - for each recent attempt that earned XP: its date, kind and a scrambled id\n"
        "Never: topics, problems, notes, goals, companies, scores, your plan or file paths.\n"
        "You start private: only people in your groups see you.\n"
        f"Privacy: {board.site()}/privacy.html\n"
        f"{board.MOTTO}"
    )


def _terminal() -> None:
    """Changes to what others can see need the player at the keyboard."""
    if not home.interactive():
        raise DevQuestError("Only you can do this: run it yourself in a terminal.")


def _ask(question: str) -> bool:
    return home.choose(question, ["No", "Yes"]) == "Yes"


def _signed_in() -> None:
    if not board.token():
        raise DevQuestError("Leaderboards are off on this computer. Run: quest board on, "
                            "or join friends with: quest group join CODE")


def _sync_now() -> None:
    """Send anything new before showing a board. A failure doesn't hide the board."""
    try:
        board.sync(force=True)
    except board.BoardError as error:
        ui.say(f"Not uploaded: {error}", style="yellow")


def open_page(address: str) -> bool:
    """Open the browser. False when it wasn't opened, so the address still needs showing."""
    desktop = os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
    if stage.active and sys.platform.startswith("linux") and not desktop:
        return False  # a text browser would draw over the screen
    return webbrowser.open(address)


# --- Signing in ---------------------------------------------------------------


def opt_in() -> bool:
    """Show what is sent, ask, then sign in. True when this computer is signed in."""
    if board.token():
        return True
    _terminal()
    ui.say(disclosure())
    if not _ask("Turn leaderboards on?"):
        ui.say("Nothing was sent.")
        return False
    sign_in()
    return True


def sign_in() -> None:
    """GitHub's device flow, run by the server: the player types a code on github.com."""
    with db.session() as conn:
        computer = board.device_id(conn)
    try:
        start = board.call("POST", "/api/login/start", {}, auth=False)
        address = str(start.get("verification_uri", ""))
        if not address.startswith("https://github.com/"):
            raise board.BoardError("The server gave an unexpected sign-in address.")
        ui.say(f"\nOpen {address} and enter this code: {board.clean(start['user_code'])}",
               style="bold")
        ui.say("Only enter a code you asked for yourself. Ctrl+C cancels.", style="dim")
        open_page(address)
        wait = max(5, int(start.get("interval") or 5))
        deadline = time.monotonic() + int(start.get("expires_in") or 900)
        while time.monotonic() < deadline:
            stage.active.sleep(wait) if stage.active else time.sleep(wait)
            found = board.call("POST", "/api/login/finish",
                               {"device_code": start["device_code"], "device_id": computer},
                               auth=False)
            if found.get("status") == "ok":
                break
            wait += 5 if found.get("slower") else 0
        else:
            raise DevQuestError("The code ran out. Try again.")
    except KeyboardInterrupt:
        raise DevQuestError("Sign-in cancelled.") from None
    board.save_sign_in(found)
    seen = "only your groups see you" if found.get("private") else "you're on the global board"
    ui.say(f"Signed in as {board.clean(found['handle'])}: {seen}.", style="green")
    _sync_now()


# --- Boards -------------------------------------------------------------------


def _rows(title: str, rows: list[dict]) -> None:
    ui.say(f"\n{title}", style="bold")
    if not rows:
        ui.say("  Nobody yet.")
        return
    names = [board.clean(row["handle"]) for row in rows]
    width = max(map(len, names))
    for name, row in zip(names, rows, strict=True):
        mark = ">" if row.get("you") else " "
        ui.say(f"{mark} {row['rank']:>3}. {name:<{width}}  "
               f"{ui.plural(row['active_days'], 'day'):>8}  {row['points']:>5} pts",
               style="bright_cyan" if row.get("you") else None)


def groups() -> list[dict]:
    return board.call("GET", "/api/groups")["groups"]


def pick_group(wanted: str) -> dict:
    """The group meant by a name or number; with only one group, nothing is needed."""
    found = groups()
    if not found:
        raise DevQuestError("You're not in a group yet. Run: quest group create NAME, "
                            "or quest group join CODE")
    names = ", ".join(f"{board.clean(g['name'])} ({g['id']})" for g in found)
    if wanted:
        found = [g for g in found
                 if wanted.casefold() in (str(g["id"]), g["name"].casefold())]
        if not found:
            raise DevQuestError(f"You're not in a group called that. Yours: {names}")
    if len(found) > 1:
        raise DevQuestError(f"Which group? Give its name or number: {names}")
    return found[0]


def show_boards(wanted: str = "", period: str = "week", as_json: bool = False) -> None:
    _signed_in()
    _sync_now()
    chosen = [pick_group(wanted)] if wanted else groups()
    if not chosen and not as_json:
        ui.say("You're not in a group yet. Run: quest group create NAME, or quest group join CODE")
        return
    found = [board.call("GET", f"/api/groups/{g['id']}/board?period={period}") for g in chosen]
    if as_json:
        ui.emit_json({"boards": found})
        return
    for data in found:
        _rows(f"{board.clean(data['group']['name'])} - {PERIODS[period]}", data["rows"])


def show_global(period: str = "week", as_json: bool = False) -> None:
    if period == "all":
        raise DevQuestError("The global board covers this week and last week.")
    if board.token():
        _sync_now()
    data = board.call("GET", f"/api/global?period={period}", auth=False)
    if as_json:
        ui.emit_json(data)
        return
    _rows(f"Global - {PERIODS[period]}", data["rows"])


def preview(as_json: bool = False) -> None:
    """Print exactly what the next upload would hold, without sending it."""
    with db.session() as conn:
        user = db.get_meta(conn, "board_user")
        body = {"entries": board.payload(conn, user, date.today())}
    if as_json:
        ui.emit_json(body)
        return
    ui.say("An upload holds exactly this:")
    ui.say(json.dumps(body, indent=2))
    if not user:
        ui.say("The ids are scrambled with your account number once you sign in.", style="dim")
    ui.say("At sign-in the server also learns your GitHub username and this computer's "
           "random id.", style="dim")


# --- Your account -------------------------------------------------------------


def private(value: str = "") -> None:
    _signed_in()
    if not value:
        hidden = board.call("GET", "/api/me")["private"]
        ui.say("You're private: only your groups see you." if hidden
               else "You're public: you're on the global board.")
        return
    if value not in ("on", "off"):
        raise DevQuestError("Use: quest board private on, or off")
    if value == "off":
        _terminal()
        ui.say("Anyone will be able to see your GitHub username, active days and points on "
               "the global board.")
        if not _ask("Go public?"):
            ui.say("You're still private.")
            return
    board.call("PUT", "/api/me/private", {"private": value == "on"})
    ui.say("You're private: only your groups see you." if value == "on"
           else "You're public: you're on the global board.", style="green")


def web() -> None:
    _signed_in()
    _terminal()
    _sync_now()
    code = board.call("POST", "/api/web/link", {})["code"]
    link = f"{board.site()}/me.html#{quote(str(code), safe='-_')}"
    ui.say("Your page. The link works once, for 5 minutes. Don't share it:")
    ui.say(link)
    open_page(link)


def turn_off() -> None:
    _signed_in()
    _terminal()
    ui.say("This computer stops uploading. What was already sent stays until "
           "'quest board delete', and other computers carry on.")
    if not _ask("Turn leaderboards off here?"):
        return
    try:
        board.call("DELETE", "/api/me/device")
    except board.BoardError as error:
        ui.say(f"The server wasn't told: {error}", style="yellow")
    board.forget()
    ui.say("Off on this computer.", style="green")


def delete_account() -> None:
    _signed_in()
    _terminal()
    ui.say("This removes your account and everything the server holds about it, on every "
           "computer. Your progress on your computers is not touched.")
    if not _ask("Delete your leaderboard account?"):
        ui.say("Nothing was deleted.")
        return
    board.call("DELETE", "/api/me")
    board.forget()
    ui.say("Your account is deleted.", style="green")


# --- Groups -------------------------------------------------------------------


def create(name: str) -> None:
    _terminal()
    if name.strip().casefold() in ACTIONS:
        raise DevQuestError(f"'{name}' is a command word. Pick another name.")
    if not opt_in():
        return
    made = board.call("POST", "/api/groups", {"name": name})
    ui.say(f"Group '{board.clean(made['name'])}' is ready. Friends join with:", style="green")
    ui.say(f"  quest group join {board.clean(made['code'])}", style="bold")


def join(code: str) -> None:
    _terminal()
    if not opt_in():
        return
    found = board.call("POST", "/api/groups/join", {"code": code})
    ui.say(f"You're in '{board.clean(found['name'])}'. See it with: quest board", style="green")


def list_groups(as_json: bool = False) -> None:
    _signed_in()
    found = groups()
    if as_json:
        ui.emit_json({"groups": found})
        return
    for group in found:
        ui.say(f"  {group['id']:>4}  {board.clean(group['name'])}  "
               f"({ui.plural(group['members'], 'member')}{', yours' if group['owner'] else ''})")
    if not found:
        ui.say("No groups yet. Run: quest group create NAME, or quest group join CODE")


def leave(wanted: str = "") -> None:
    _signed_in()
    _terminal()
    group = pick_group(wanted)
    if _ask(f"Leave '{board.clean(group['name'])}'?"):
        board.call("DELETE", f"/api/groups/{group['id']}/members/me")
        ui.say("You left.")


def delete_group(wanted: str = "") -> None:
    _signed_in()
    _terminal()
    group = pick_group(wanted)
    if _ask(f"Delete '{board.clean(group['name'])}' for everyone in it?"):
        board.call("DELETE", f"/api/groups/{group['id']}")
        ui.say("The group is deleted.")


def invite(wanted: str = "", reset: bool = False) -> None:
    _signed_in()
    group = pick_group(wanted)
    if reset:
        _terminal()
        if not _ask("Make a new code? The old one stops working."):
            return
    found = board.call("POST" if reset else "GET", f"/api/groups/{group['id']}/code",
                       {} if reset else None)
    ui.say(f"quest group join {board.clean(found['code'])}", style="bold")


def remove(handle: str, wanted: str = "") -> None:
    _signed_in()
    _terminal()
    group = pick_group(wanted)
    if not handle.replace("-", "").replace("_", "").isalnum():
        raise DevQuestError("That isn't a GitHub username.")
    if _ask(f"Remove {handle} from '{board.clean(group['name'])}'? They can't rejoin."):
        board.call("DELETE", f"/api/groups/{group['id']}/members/{handle}")
        ui.say(f"{handle} was removed.")


# --- Commands -----------------------------------------------------------------


def board_cmd(
    words: Annotated[list[str] | None, typer.Argument(
        metavar="[GROUP | global | on | off | preview | web | delete | private on|off]",
        help="A group to show, 'global', or an action.")] = None,
    last: Annotated[bool, typer.Option("--last", help="Last week.")] = False,
    everything: Annotated[bool, typer.Option("--all", help="All time (groups).")] = False,
    as_json: Json = False,
) -> None:
    """Leaderboards, if you want them. Alone: your groups' boards."""
    words = words or []
    first = words[0].casefold() if words else ""
    period = "all" if everything else "last" if last else "week"
    if first == "global":
        show_global(period, as_json)
    elif first == "private":
        private(words[1].casefold() if len(words) > 1 else "")
    elif first == "preview":
        preview(as_json)
    elif first == "on":
        _terminal()
        if board.token():
            ui.say("Leaderboards are already on here.")
        else:
            opt_in()
    elif first in ("off", "web", "delete"):
        {"off": turn_off, "web": web, "delete": delete_account}[first]()
    else:
        show_boards(" ".join(words), period, as_json)


@group_app.callback(invoke_without_command=True)
def group_list(context: typer.Context, as_json: Json = False) -> None:
    """List your groups."""
    if not context.invoked_subcommand:
        list_groups(as_json)


@group_app.command("create")
def create_cmd(name: str) -> None:
    """Make a group and get its invite code."""
    create(name)


@group_app.command("join")
def join_cmd(code: str) -> None:
    """Join a friend's group with its code."""
    join(code)


@group_app.command("leave")
def leave_cmd(group: Group = "") -> None:
    """Leave a group."""
    leave(group)


@group_app.command("delete")
def delete_cmd(group: Group = "") -> None:
    """Delete a group you own."""
    delete_group(group)


@group_app.command("code")
def code_cmd(group: Group = "", reset: Annotated[bool, typer.Option(
        "--reset", help="Replace the code (owner).")] = False) -> None:
    """Show a group's invite code (owner)."""
    invite(group, reset)


@group_app.command("remove")
def remove_cmd(handle: str, group: Group = "") -> None:
    """Remove a member, who can't rejoin (owner)."""
    remove(handle, group)


def register(app: typer.Typer) -> None:
    app.command("board")(board_cmd)
    app.add_typer(group_app, name="group")


# --- The game's menu ----------------------------------------------------------


def _text(question: str) -> str:
    try:
        return ui.ask(f"{question} (blank to cancel): ").strip()
    except (KeyboardInterrupt, EOFError):
        return ""


def _show_periods() -> None:
    picked = home.choose("Which?", ["This week", "Last week", "All time"])
    if picked:
        show_boards(period={"This week": "week", "Last week": "last", "All time": "all"}[picked])


def _go_public_or_private() -> None:
    if board.call("GET", "/api/me")["private"]:
        ui.say("You're private: only your groups see you.")
        private("off")  # says what becomes public, then asks
        return
    ui.say("You're public: you're on the global board.")
    if _ask("Go private?"):
        private("on")


def _manage() -> None:
    found = groups()
    if not found:
        ui.say("You're not in a group yet.")
        return
    labels = {f"{board.clean(g['name'])} ({g['id']})": g for g in found}
    picked = home.choose("Which group?", [*labels, "Back"])
    if picked not in labels:
        return
    group = labels[picked]
    number = str(group["id"])
    owner = {
        "Show the invite code": lambda: invite(number),
        "Make a new invite code": lambda: invite(number, reset=True),
        "Remove a member": lambda: (name := _text("Their GitHub username")) and remove(
            name, number),
        "Delete the group": lambda: delete_group(number),
    } if group["owner"] else {}
    actions = {**owner, "Leave the group": lambda: leave(number)}
    choice = home.choose("Do what?", [*actions, "Back"])
    if choice in actions:
        actions[choice]()


def menu_actions() -> dict:
    """What the Leaderboards menu offers, depending on whether this computer is signed in."""
    both = {
        "Join a group": lambda: (code := _text("Invite code")) and join(code),
        "Create a group": lambda: (name := _text("Group name")) and create(name),
        "Global board": show_global,
        "See what would be sent": preview,
    }
    if not board.token():
        return {"Turn leaderboards on": opt_in, **both}
    return {
        "Group boards": _show_periods,
        **both,
        "Manage a group": _manage,
        "My page on the website": web,
        "Public or private": _go_public_or_private,
        "Log out on this computer": turn_off,
        "Delete my account": delete_account,
    }


def _title() -> str:
    """The menu's heading, which says who this computer is signed in as."""
    if not board.token():
        return "Leaderboards"
    with db.session() as conn:
        name = db.get_meta(conn, "board_handle")
    return f"Leaderboards (signed in as {name})" if name else "Leaderboards"


def menu() -> None:
    while True:
        actions = menu_actions()
        ui.say()
        picked = home.choose(_title(), [*actions, "Back"])
        if picked not in actions:
            return
        try:
            actions[picked]()
        except DevQuestError as error:
            ui.say(str(error), style="red")

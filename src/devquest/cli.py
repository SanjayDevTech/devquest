"""The `quest` command."""

import json
import os
import shutil
import subprocess
import sys
from dataclasses import asdict
from datetime import date, datetime
from importlib import resources
from pathlib import Path
from typing import Annotated

import typer

from . import (
    DevQuestError,
    animate,
    arena,
    attempts,
    board,
    checks,
    cli_board,
    cli_progress,
    db,
    doctor,
    home,
    hud,
    leetcode,
    messages,
    notes,
    paths,
    rules,
    study,
    today,
    transfer,
    ui,
    update,
)
from . import plan as plans

app = typer.Typer(add_completion=False, pretty_exceptions_enable=False,
                  help="DevQuest: a terminal learning game. Just run: quest")
plan_app = typer.Typer(help="Change your plan by talking. Also: show, path, apply.")
topic_app = typer.Typer(help="Add or list topics.", no_args_is_help=True)
app.add_typer(plan_app, name="plan")
app.add_typer(topic_app, name="topic")
leetcode_app = typer.Typer(help="Optionally check passes against your LeetCode account.",
                           no_args_is_help=True)
app.add_typer(leetcode_app, name="leetcode")
cli_progress.register(app)
cli_board.register(app)

Json = Annotated[bool, typer.Option("--json", help="Machine-readable output.")]


def now() -> datetime:
    return datetime.now().astimezone()


def need_plan(conn, day: date) -> tuple[plans.Plan, str]:
    loaded = plans.load_active(conn, day)
    if loaded is None:
        raise DevQuestError("No plan yet. Run: quest")
    return loaded


def print_version(wanted: bool) -> None:
    if wanted:
        typer.echo(f"DevQuest {update.current()}")
        raise typer.Exit


@app.callback(invoke_without_command=True)
def main_screen(context: typer.Context, version: Annotated[bool, typer.Option(
        "--version", "-V", callback=print_version, is_eager=True,
        help="Show the version and exit.")] = False) -> None:
    """Open the home screen."""
    if context.invoked_subcommand:
        return
    if home.interactive():
        if not paths.database().exists():
            init(None)  # first run: set up, then go straight into the game
            return
        from . import app as game

        game.play()
        return
    with db.session() as conn:
        home.dashboard(conn, now().date())


@app.command(hidden=True)
def init(template: Annotated[str | None, typer.Option(
        help="Start from a template without Claude: interview-prep or blank.")] = None) -> None:
    """Create the data folder and database."""
    text = None
    if template:
        folder = resources.files("devquest") / "data" / "templates"
        names = sorted(p.name[:-5] for p in folder.iterdir() if p.name.endswith(".toml"))
        if template not in names:
            raise DevQuestError(f"No template '{template}'. Choose from: {', '.join(names)}")
        text = (folder / f"{template}.toml").read_text(encoding="utf-8")
    moment = now()
    with db.session(create=True) as conn:
        arena.ensure()
        if text:
            if plans.latest(conn):
                ui.say("You already have a plan, so the template wasn't applied. "
                       "Change it with: quest plan apply FILE")
            else:
                change = plans.prepare(conn, text, moment.date())
                plans.apply(conn, change, moment.date(), moment, use_today=True)
                ui.say(f"Plan created from the {template} template: {paths.plan_file()}")
    try:
        offer_leetcode()
    except typer.Abort:  # no answer to give, or Ctrl+C: these questions are optional
        ui.say("Skipped the optional LeetCode setup.")
    if text and home.interactive():  # without a template, making the plan asks this
        from . import app as game

        game.ask_list_for_new_plan()
        game.offer_leaderboards(new_player=True)
    ui.say(f"DevQuest is ready. Your data is in {paths.home()}")
    with db.session() as conn:
        has_plan = plans.latest(conn) is not None
    if not has_plan and home.interactive() and shutil.which("claude"):
        from . import app as game

        game.play()  # straight on to making the plan
    else:
        ui.say("Next, run: quest")


def offer_leetcode() -> None:
    """Ask once, during init, about the optional LeetCode features."""
    if not home.interactive():
        return
    with db.session() as conn:
        if db.get_meta(conn, "leetcode_asked") or leetcode.username(conn):
            return
    ui.say()
    ui.say("Optional: LeetCode. DevQuest works fully without it.", style="bold")
    ui.say(leetcode.WARNING, style="yellow")
    if typer.confirm("Check your passes against your LeetCode account? (optional)",
                     default=False):
        name = typer.prompt("LeetCode username (Enter to skip)", default="",
                            show_default=False).strip()
        if name:
            try:
                with db.session() as conn:
                    leetcode.connect(conn, name)
                ui.say(f"Connected to {name}.")
            except DevQuestError as error:
                ui.say(str(error), style="red")
                ui.say("Skipped. You can try later: quest leetcode connect USERNAME")
    offer_leetcode_mcp()  # asked separately: either can be used without the other
    with db.session() as conn:
        db.set_meta(conn, "leetcode_asked", "yes")
    ui.say()


def offer_leetcode_mcp() -> None:
    ui.say()
    ui.say("Optional: Claude can also use leetcode-mcp-server, a third-party tool, to look up "
           "problems and, with your session cookie, read your submitted code.")
    if not typer.confirm("Add it to DevQuest's Claude Code folder? (optional)", default=False):
        return
    if not shutil.which("npx"):
        ui.say("It needs Node.js 20 or newer, and npx wasn't found. Skipped.")
        return
    arena.add_leetcode_mcp()
    ui.say("Added. Claude Code will ask you to approve it the next time you play.")
    offer_leetcode_session()


def offer_leetcode_session() -> None:
    ui.say()
    ui.say(leetcode.SESSION_WARNING, style="yellow")
    if not typer.confirm("Save your session cookie? (optional)", default=False):
        return
    ui.say(leetcode.SESSION_HELP)
    pasted = typer.prompt("Paste it here (hidden; Enter to skip)", default="",
                          show_default=False, hide_input=True)
    if not pasted.strip():
        return
    try:
        value = leetcode.clean_session(pasted)
    except DevQuestError as error:
        ui.say(f"{error} Skipped. Try again with: quest leetcode session", style="red")
        return
    name = leetcode.signed_in_as(value)
    if name == "":
        ui.say("LeetCode says that cookie isn't signed in, so it wasn't saved. Copy it again, "
               "then run: quest leetcode session", style="red")
        return
    leetcode.save_session(value)
    ui.say(f"Saved. Signed in as {name}." if name else
           "Saved, but LeetCode couldn't be reached to check it.")


@app.command(hidden=True)
def play(classic: Annotated[bool, typer.Option(
        "--classic", help="Play inside Claude Code instead.")] = False) -> None:
    """Play DevQuest on its own screen, taught through your Claude Code."""
    if not classic:
        from . import app as game

        game.play()
        return
    day = now().date()
    with db.session() as conn:
        has_plan = plans.load_active(conn, day) is not None
    claude = shutil.which("claude")
    if not claude:
        ui.say("Claude Code isn't installed, or 'claude' isn't on PATH.")
        ui.say("Install it from https://code.claude.com/docs/en/setup, sign in with your "
               "Claude plan, then run: quest")
        raise typer.Exit(1)
    if os.environ.get("ANTHROPIC_API_KEY"):
        ui.say("ANTHROPIC_API_KEY is set, so usage may be billed to the API instead of your "
               "Claude plan.", style="yellow")
        if not typer.confirm("Continue anyway?", default=False):
            raise typer.Exit(1)
    skills = doctor.skills_folder()
    skill = "quest-menu" if has_plan else "quest-setup"
    if not (skills / skill / "SKILL.md").exists():
        ui.say(f"The /{skill} skill isn't installed. In the DevQuest folder, run: "
               "uv run install.py")
        raise typer.Exit(1)
    folder = arena.ensure()
    with db.session() as conn:
        ui.say(f"{messages.pick(conn, 'loading')}...")
    subprocess.run([claude, f"/{skill}"], cwd=folder, check=False)


@plan_app.callback(invoke_without_command=True)
def plan_talk(context: typer.Context) -> None:
    """Change your plan by talking. Also: show, path, apply."""
    if context.invoked_subcommand:
        return
    if not home.interactive():
        print(context.get_help())
        return
    if not paths.database().exists():
        init(None)  # nothing to change yet: set up first
        return
    from . import app as game

    game.plan_command()


@plan_app.command("path")
def plan_path(as_json: Json = False) -> None:
    """Say where the plan file is."""
    if as_json:
        ui.emit_json({"path": str(paths.plan_file()), "data_folder": str(paths.home())})
    else:
        ui.say(str(paths.plan_file()))


@plan_app.command("show")
def plan_show(as_json: Json = False) -> None:
    """Show the current plan."""
    day = now().date()
    with db.session() as conn:
        plan, sha = need_plan(conn, day)
        newest = plans.latest(conn)
        pending = newest["effective_from"] if newest["sha"] != sha else None
    phase = plan.phase_on(day)
    if as_json:
        ui.emit_json({**asdict(plan), "phase_today": phase.name if phase else None,
                      "pending_change_from": pending, "goal_line": ui.goal_line(plan, day),
                      "path": str(paths.plan_file())})
        return
    ui.say(plan.name, style="bold")
    if plan.background:
        ui.say(plan.background)
    ui.say(f"Goal: {plan.goal or '-'}")
    if plan.goal_date:
        ui.say(f"Goal date: {plan.goal_date} ({plan.date_status})")
    ui.say("Tasks:")
    for task in plan.tasks:
        when = ", ".join(task.weekdays) if task.schedule == "weekdays" else task.schedule
        times = f" x{task.count}" if task.count > 1 else ""
        ui.say(f"  {task.title}{times}: {when}, {task.xp} XP, proof: {task.proof}")
    areas: dict[str, int] = {}
    for topic in plan.topics:
        areas[topic.area] = areas.get(topic.area, 0) + 1
    ui.say("Topics: " + (", ".join(f"{a} {n}" for a, n in areas.items()) or "none yet"))
    for item in plan.phases:
        current = " (now)" if item == phase else ""
        ui.say(f"Phase: {item.name}, {item.start} - {item.end}{current}")
    if pending:
        ui.say(f"A changed plan starts on {pending}.")


@plan_app.command("apply")
def plan_apply(
    file: Path,
    yes: Annotated[bool, typer.Option("--yes", help="Don't ask for confirmation.")] = False,
    today_: Annotated[bool, typer.Option("--today", help="Start today, not tomorrow.")] = False,
) -> None:
    """Check a changed plan, show what changes, then apply it."""
    try:
        text = paths.read_text(file)
    except OSError as error:
        raise DevQuestError(f"Can't read {file}: {error.strerror}") from None
    except UnicodeDecodeError:
        raise DevQuestError(f"{file} isn't a UTF-8 text file.") from None
    moment = now()
    with db.session() as conn:
        change = plans.prepare(conn, text, moment.date())
        current = plans.latest(conn)
        same = current is not None and current["toml"] == change.text
        if same and not (today_ and current["effective_from"] > moment.date().isoformat()):
            ui.say("Nothing to change: this is already the plan.")
            return
        for line in change.lines or ["Only comments or layout changed."]:
            ui.say(f"  {line}")
        if not yes and not typer.confirm("Apply this plan?", default=False):
            ui.say("Left the old plan as it was.")
            return
        start = plans.apply(conn, change, moment.date(), moment, today_)
    ui.say("Plan applied, starting " + ("today." if start == moment.date() else f"{start}."))


@app.command("today")
def today_cmd(as_json: Json = False) -> None:
    """Show today's tasks."""
    day = now().date()
    with db.session() as conn:
        plan, sha = need_plan(conn, day)
        quests = today.ensure(conn, plan, sha, day)
        reviews = attempts.due(conn, plan, day)
    phase = plan.phase_on(day)
    if as_json:
        with db.session() as conn:
            boss = attempts.boss_info(conn, plan, day)
            check = checks.next_due(conn, day)
            account = bool(leetcode.username(conn))
        for quest in quests:
            quest["resources"] = study.resources(plan, quest["topic"], quest["topic_title"])
        with db.session() as conn:
            listed = {"name": today.problem_list(conn, plan),
                      "chosen": bool(db.get_meta(conn, "problem_list"))}
        ui.emit_json({"date": day, "phase": phase.name if phase else None, "quests": quests,
                      "problem_list": listed,
                      "reviews_due": len(reviews), "boss": boss,
                      "check_due": check is not None and check <= day,
                      "leetcode_account": account})
        return
    ui.say(f"Today's quests{f' - {phase.name}' if phase else ''}", style="bold")
    for number, quest in enumerate(quests, 1):
        ui.say(ui.quest_line(number, quest))
        if quest["url"]:
            ui.say(f"       {quest['url']}")
    if not quests:
        ui.say("  Nothing planned today.")
    if reviews:
        ui.say(f"{ui.plural(len(reviews), 'review')} due. See: quest due")


@app.command()
def due(as_json: Json = False) -> None:
    """List the reviews due today."""
    day = now().date()
    with db.session() as conn:
        plan, _ = need_plan(conn, day)
        reviews = attempts.due(conn, plan, day)
    if as_json:
        ui.emit_json({"date": day, "reviews": reviews})
        return
    if not reviews:
        ui.say("No reviews due today.")
    for review in reviews:
        ui.say(ui.review_line(review))


@app.command("update")
def update_cmd(check: Annotated[bool, typer.Option(
        "--check", help="Only say whether there is an update.")] = False,
    auto: Annotated[str, typer.Option(help="on or off: the daily check.")] = "") -> None:
    """Install the latest DevQuest. Your plan and progress stay."""
    from . import update

    if auto:
        if auto not in ("on", "off"):
            raise DevQuestError("Use: quest update --auto on, or --auto off")
        with db.session() as conn:
            db.set_meta(conn, "update_check", auto)
        ui.say(f"The daily update check is {auto}.")
        return
    latest = update.fetch()
    if check:
        if not latest:
            ui.say("Couldn't reach GitHub to check.")
        elif update._parts(latest) > update._parts(update.current()):
            ui.say(f"Version {latest} is available. You have {update.current()}. Run: quest update")
        else:
            ui.say(f"You're up to date ({update.current()}).")
        return
    update.install()


@app.command("doctor")
def doctor_cmd(as_json: Json = False) -> None:
    """Check that everything DevQuest needs is in place."""
    found = doctor.run()
    if as_json:
        ui.emit_json({"ok": doctor.passed(found), "checks": [asdict(c) for c in found]})
    else:
        for line in doctor.lines(found):
            ui.say(line)
    if not doctor.passed(found):
        raise typer.Exit(1)


@app.command("screen")
def screen_cmd(choice: Annotated[str, typer.Argument(
        help="full or plain. Leave out to see which is in use.")] = "") -> None:
    """Fullscreen display, or the plain one."""
    from . import stage

    if not choice:
        ui.say(f"The display is {stage.choice()}. Change it with: quest screen full, or plain")
        return
    if choice not in stage.SCREENS:
        raise DevQuestError("Use: quest screen full, or quest screen plain")
    with db.session() as conn:
        db.set_meta(conn, "screen", choice)
    ui.say(f"The display is now {choice}.")


@app.command("chat", hidden=True)
def chat_cmd(light: Annotated[bool, typer.Option(
        "--light", help="Leave your MCP servers and connectors out, to use fewer tokens.")] = False,
) -> None:
    """Chat with Claude Code's full abilities on DevQuest's own screen."""
    from . import chat

    chat.run(light)


@app.command("hud")
def hud_cmd(hook: Annotated[bool, typer.Option(
        "--hook", help="As a Claude Code session-start message.")] = False) -> None:
    """Print the game dashboard."""
    try:
        with db.session() as conn:
            screen = hud.text(conn, now().date())
    except Exception:
        if not hook:
            raise
        screen = "DevQuest: run /quest-menu"  # a hook must never show an error
    if hook:
        print(json.dumps({"systemMessage": "\n" + screen}))
    else:
        print(screen)


@app.command()
def stats(as_json: Json = False) -> None:
    """Show streak, XP, level, weakest topics and days to the goal."""
    day = now().date()
    with db.session() as conn:
        plan, _ = need_plan(conn, day)
        progress = attempts.progress(conn)
        streak = attempts.streak(conn, day)
        weakest = attempts.ranked_topics(conn)
        sure, provisional = attempts.standing(conn)
        journey = attempts.journey(conn) if progress.level >= 50 else None
    if as_json:
        ui.emit_json({
            "name": plan.name, "goal": plan.goal, "level": progress.level,
            "medal": progress.medal, "xp": progress.xp, "next_level_xp": progress.next_level_xp,
            "xp_today": progress.xp_by_day.get(day, 0), "streak": streak,
            "waiting_for_boss_to_reach_level": progress.waiting_gate, "weakest_topics": weakest,
            "confirmed_topics": sure, "provisional_topics": provisional,
            "goal_date": plan.goal_date, "date_status": plan.date_status,
            "goal_line": ui.goal_line(plan, day), "journey": journey,
        })
        return
    for line in home.level_lines(progress, streak):
        ui.say(line)
    ui.say(f"XP today: {progress.xp_by_day.get(day, 0)}")
    if sure or provisional:
        ui.say(f"Topics confirmed: {sure}, provisional: {provisional}")
    if weakest:
        ui.say("Weakest topics:")
        for topic in weakest:
            ui.say(f"  {topic['title']} ({round(topic['strength'] * 100)}%)")
    goal = ui.goal_line(plan, day)
    if goal:
        ui.say(goal)
    if journey:
        for line in home.ending_lines(journey):
            ui.say(line)


@app.command()
def note(
    topic: Annotated[str, typer.Argument(help="Topic id or title; a new name adds a topic.")] = "",
    text: Annotated[str, typer.Argument(help="The note; leave out to read them.")] = "",
    notes_file: Annotated[Path | None, typer.Option(help="UTF-8 file with the note.")] = None,
    edit: Annotated[bool, typer.Option("--edit", help="Change a topic's saved notes.")] = False,
    replace: Annotated[bool, typer.Option(
        "--replace", help="The new text takes the place of the topic's notes.")] = False,
    as_json: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Keep your own notes on a topic. No XP, and Claude isn't involved."""
    if notes_file:
        try:
            text = paths.read_text(notes_file)
        except (OSError, UnicodeDecodeError):
            raise DevQuestError(f"Can't read the notes file as UTF-8: {notes_file}") from None
    if edit:
        if not topic or text or as_json:
            raise DevQuestError('Use --edit with a topic only: quest note "TOPIC" --edit')
        if not home.interactive():
            raise DevQuestError("Editing needs a terminal.")
    if replace and not (topic and text):
        raise DevQuestError('Use --replace with a topic and the new notes.')
    day = now().date()
    with db.session() as conn:
        need_plan(conn, day)
        if not topic:
            titles = {r["id"]: r["title"] for r in attempts.topics(conn, include_archived=True)}
            found = [{"topic": t, "title": titles.get(t, t), "notes": n}
                     for t, n in notes.counts().items()]
        elif text:
            row = notes.topic_for(conn, topic, day)
        else:
            row = notes.find(conn, topic)
    if not topic:
        if as_json:
            ui.emit_json(found)
        else:
            for item in found:
                ui.say(f"{item['title']}  ({ui.plural(item['notes'], 'note')})")
            if not found:
                ui.say('No notes yet. Add one: quest note "TOPIC" "what you learned"')
        return
    if edit:
        old = notes.read(row["id"]) if row else ""
        if not old:
            raise DevQuestError(f"No notes on '{topic}' yet.")
        from . import app as game

        changed = game.write_note(old)
        if not changed or changed == old:
            ui.say("Nothing changed.")
            return
        notes.replace(row["id"], row["title"], changed, day)
        ui.say(f"Saved your notes on {row['title']}.")
        return
    if text:
        (notes.replace if replace else notes.add)(row["id"], row["title"], text, day)
    saved = notes.read(row["id"]) if row else ""
    if as_json:
        ui.emit_json({"topic": row["id"] if row else None, "notes": saved})
    elif text:
        ui.say(f"Saved a note on {row['title']}.")
    else:
        ui.say(saved or f"No notes on '{topic}' yet.")


@app.command()
def log(
    task_type: Annotated[str, typer.Option("--type", help="leetcode, concept, duel, build, "
                                                          "review, boss, learned or your own.")],
    result: Annotated[str, typer.Option(help="pass, partial or miss.")],
    topic: Annotated[str, typer.Option(help="Topic id.")] = "",
    item: Annotated[str, typer.Option(help="Problem id within the topic.")] = "",
    difficulty: Annotated[str, typer.Option(help="easy, medium or hard.")] = "",
    hints: Annotated[int, typer.Option(help="Hints used.")] = 0,
    minutes: Annotated[int, typer.Option(help="Minutes spent.")] = 0,
    score: Annotated[float | None, typer.Option(help="0 to 5.")] = None,
    notes: Annotated[str, typer.Option(help="Summary or notes.")] = "",
    notes_file: Annotated[Path | None, typer.Option(help="UTF-8 file with the notes.")] = None,
    commit: Annotated[str | None, typer.Option(help="Proof: commit hash.")] = None,
    repo: Annotated[str | None, typer.Option(help="Folder of the commit's repo.")] = None,
    test: Annotated[str | None, typer.Option(help="Proof: test command that passes.")] = None,
    test_dir: Annotated[str | None, typer.Option("--dir", help="Folder for --test.")] = None,
    file: Annotated[str | None, typer.Option(help="Proof: solution file.")] = None,
    covered: Annotated[list[str] | None, typer.Option(help="Boss: a topic covered.")] = None,
    gap: Annotated[list[str] | None, typer.Option(help="Boss: a topic to review.")] = None,
) -> None:
    """Save an attempt."""
    if notes_file:
        try:
            notes = paths.read_text(notes_file)
        except (OSError, UnicodeDecodeError):
            raise DevQuestError(f"Can't read the notes file as UTF-8: {notes_file}") from None
    entry = attempts.Entry(task_type, result, topic, item, difficulty, hints, minutes, score,
                           notes, covered or [], gap or [], commit, repo, test, test_dir, file)
    moment = now()
    with db.session() as conn:
        plan, sha = need_plan(conn, moment.date())
        today.ensure(conn, plan, sha, moment.date())
        fun = animate.enabled(plan.fun)
        if test and fun:
            with ui.console().status(messages.pick(conn, "loading") + "..."):
                saved = attempts.record(conn, plan, sha, entry, moment)
        else:
            saved = attempts.record(conn, plan, sha, entry, moment)
        line = messages.pick(conn, moment_category(saved, result))
    announce(saved, line, fun)


def moment_category(saved: attempts.Recorded, result: str) -> str:
    """Which kind of line suits this attempt."""
    if saved.after.level > saved.before.level:
        return "level_up"
    if result == "miss":
        return "miss"
    if saved.days_away >= 2:
        return "comeback"
    if saved.first_today:
        return "first_quest"
    return "pass" if result == "pass" else "encouragement"


def level_fraction(progress: rules.Progress) -> float:
    start = rules.total_xp_for_level(progress.level)
    end = progress.next_level_xp
    return 1.0 if end is None else (progress.xp - start) / (end - start)


def announce(saved: attempts.Recorded, line: str, fun: bool) -> None:
    """Report a saved attempt using the real numbers."""
    before, after = saved.before, saved.after
    level_up = after.level if after.level > before.level else None
    medal = after.medal if after.medal != before.medal else None
    milestone = next((m for m in animate.STREAK_MILESTONES
                      if saved.streak_before < m <= saved.streak_after), None)
    ui.say(f"Saved. +{saved.xp} XP. {after.xp} XP total.")
    if not fun:
        for text in hud.banner(level_up, medal, milestone):
            ui.say(text)
    if fun:
        animate.finish(level_fraction(before), level_fraction(after), level_up, medal, milestone)
    for text in home.level_lines(after, saved.streak_after):
        ui.say(text)
    if level_up:
        ui.say(f"Level up! You are now level {level_up}.", style="bold green")
    if medal:
        ui.say(f"New medal: {medal}!", style="bold yellow")
    if milestone:
        ui.say(f"{milestone}-day streak!", style="bold magenta")
    ui.say(line)


@topic_app.command("add")
def topic_add(
    title: str,
    area: Annotated[str, typer.Option(help="Skill area, such as Backend.")],
    topic_id: Annotated[str, typer.Option(
        "--id", help="Defaults to one made from the title.")] = "",
) -> None:
    """Add a topic of your own."""
    topic_id = topic_id or plans.topic_slug(title)
    if not plans.SLUG.match(topic_id) or not title.strip() or not area.strip():
        raise DevQuestError("A topic needs a title, an area and an id of lower-case letters, "
                            "digits and hyphens.")
    with db.session() as conn:
        row = conn.execute("SELECT archived_on FROM topics WHERE id = ?", (topic_id,)).fetchone()
        if row and row["archived_on"] is None:
            raise DevQuestError(f"The topic '{topic_id}' already exists.")
        conn.execute(
            "INSERT INTO topics (id, title, area, source, created_on) VALUES (?, ?, ?, 'user', ?) "
            "ON CONFLICT (id) DO UPDATE SET archived_on = NULL, source = 'user'",
            (topic_id, title.strip(), area.strip(), now().date().isoformat()))
    ui.say(f"Topic added: {topic_id}")


@topic_app.command("list")
def topic_list(as_json: Json = False) -> None:
    """List topics and how strong each is."""
    with db.session() as conn:
        plans.load_active(conn, now().date())
        results = attempts.topic_results(conn)
        rows = [
            {"id": r["id"], "title": r["title"], "area": r["area"], "source": r["source"],
             "attempts": len(results.get(r["id"], [])),
             "strength": round(attempts.strength(results[r["id"]]), 2)
             if r["id"] in results else None}
            for r in attempts.topics(conn)
        ]
    if as_json:
        ui.emit_json({"topics": rows})
        return
    for row in rows:
        score = "new" if row["strength"] is None else f"{round(row['strength'] * 100)}%"
        ui.say(f"  {row['id']:<28} {row['area']:<12} {score:>4}  {row['title']}")
    if not rows:
        ui.say("No topics yet. Add one with: quest topic add TITLE --area AREA")


@leetcode_app.command("connect")
def leetcode_connect(username: str) -> None:
    """Turn the account check on, after a warning. Only you can agree to it."""
    if not home.interactive():
        raise DevQuestError("Run this yourself in a terminal: it needs your own yes. "
                            f"quest leetcode connect {username}")
    ui.say(leetcode.WARNING, style="yellow")
    if not typer.confirm("Do you accept that risk?", default=False):
        ui.say("Left off. Nothing was sent to LeetCode.")
        return
    with db.session() as conn:
        leetcode.connect(conn, username)
    ui.say(f"Connected to {username}. A LeetCode pass is now checked against that account.")
    arena.ensure()
    offer_leetcode_mcp()


@leetcode_app.command("session")
def leetcode_session() -> None:
    """Save or replace your session cookie, after a warning."""
    if not home.interactive():
        raise DevQuestError("Run this yourself in a terminal: it needs your own yes. "
                            "quest leetcode session")
    arena.ensure()
    if arena.has_leetcode_mcp():
        offer_leetcode_session()
    else:
        offer_leetcode_mcp()


@leetcode_app.command("mcp", hidden=True)
def leetcode_mcp() -> None:
    """Start the LeetCode MCP server. Claude Code runs this."""
    raise typer.Exit(arena.run_leetcode_mcp(leetcode.session()))


@leetcode_app.command("disconnect")
def leetcode_disconnect() -> None:
    """Turn the account check off."""
    with db.session() as conn:
        leetcode.disconnect(conn)
    arena.remove_leetcode_mcp()
    leetcode.remove_session()
    ui.say("Disconnected. LeetCode passes need a file, commit or test again.")


@leetcode_app.command("status")
def leetcode_status(as_json: Json = False) -> None:
    """Say whether the account check is on."""
    with db.session() as conn:
        name = leetcode.username(conn)
    if as_json:
        ui.emit_json({"connected": bool(name), "username": name,
                      "session_saved": bool(leetcode.session())})
    else:
        ui.say(f"Connected to {name}." if name else "Not connected.")
        ui.say("Session cookie saved." if leetcode.session() else "No session cookie saved.")


@app.command()
def export(file: Path) -> None:
    """Save your plan and progress to a JSON file."""
    with db.session() as conn:
        data = transfer.export_data(conn, now())
    try:
        paths.write_text(file, json.dumps(data, indent=1) + "\n")
    except OSError as error:
        raise DevQuestError(f"Can't write {file}: {error.strerror}") from None
    ui.say(f"Exported {ui.plural(len(data['attempts']), 'attempt')} to {file.resolve()}")


@app.command("import")
def import_(file: Path) -> None:
    """Load an export from another machine, or results from the Claude chat skill."""
    data = transfer.read(file)
    if data.get("format") == transfer.RESULTS_FORMAT:
        with db.session() as conn:
            before = attempts.progress(conn).xp
            found = transfer.import_results(conn, data, now())
            after = attempts.progress(conn)
        ui.say(f"Imported {ui.plural(found.added, 'new attempt')}. "
               f"+{after.xp - before} XP, {after.xp} XP total, level {after.level}.")
        if found.notes:
            ui.say(f"Added {ui.plural(found.notes, 'note')}.")
        for attempt_id, what in found.need_proof:
            ui.say(f"No XP yet for {what}. Add proof: quest prove {attempt_id[:8]} --file PATH")
        return
    with db.session(create=True) as conn:
        added = transfer.import_data(conn, data, now().date())
        arena.ensure()
    ui.say(f"Imported {ui.plural(added, 'new attempt')}.")


@app.command()
def prove(
    attempt_id: str,
    commit: Annotated[str | None, typer.Option(help="Proof: commit hash.")] = None,
    repo: Annotated[str | None, typer.Option(help="Folder of the commit's repo.")] = None,
    test: Annotated[str | None, typer.Option(help="Proof: test command that passes.")] = None,
    test_dir: Annotated[str | None, typer.Option("--dir", help="Folder for --test.")] = None,
    file: Annotated[str | None, typer.Option(help="Proof: solution file.")] = None,
) -> None:
    """Add proof to a pass saved without it, such as one done in the Claude app."""
    moment = now()
    with db.session() as conn:
        plan, _ = need_plan(conn, moment.date())
        fun = animate.enabled(plan.fun)
        saved = attempts.prove(
            conn, lambda sha: plans.by_sha(conn, sha) or plan, attempt_id, moment.date(),
            commit_hash=commit, repo=repo, test=test, test_dir=test_dir, file=file)
        line = messages.pick(conn, moment_category(saved, "pass"))
    announce(saved, line, fun)


@app.command()
def undo(
    attempt_id: Annotated[str, typer.Argument(
        help="Which one, from --list. Leave out for the latest.")] = "",
    listing: Annotated[bool, typer.Option(
        "--list", help="Show the last 10 with their ids.")] = False,
    yes: Annotated[bool, typer.Option("--yes", help="Don't ask for confirmation.")] = False,
    as_json: Json = False,
) -> None:
    """Remove a saved attempt, along with its proof and XP."""
    with db.session() as conn:
        if listing:
            found = attempts.history(conn)
        else:
            entry = attempts.describe(conn, attempt_id)
    if listing:
        if as_json:
            ui.emit_json({"attempts": found})
            return
        for item in found:
            ui.say(ui.attempt_line(item))
        if not found:
            ui.say("Nothing saved yet.")
        return
    ui.say(ui.attempt_line(entry))
    if not yes and not typer.confirm("Remove this?", default=False):
        ui.say("Nothing was removed.")
        return
    with db.session() as conn:
        attempts.undo(conn, entry["id"])
        after = attempts.progress(conn)
    ui.say(f"Removed. {after.xp} XP total, level {after.level}. {ui.UNDO_NOTE}")


@app.command("problems")
def problems_cmd(
    name: Annotated[str, typer.Argument(help="blind75, neetcode150 or own.")] = "",
    links: Annotated[list[str] | None, typer.Argument(help="For own: the problems' links.")] = None,
) -> None:
    """Show or choose which problem list comes first."""
    day = now().date()
    with db.session() as conn:
        plan, _ = need_plan(conn, day)
        if name:
            if name not in today.LISTS:
                raise DevQuestError("The list is blind75, neetcode150 or own.")
            if name == "own":
                slugs = [found for link in links or [] if (found := leetcode.slug(link))]
                if not slugs:
                    raise DevQuestError("Give the LeetCode links of your own set.")
                missing = set(slugs) - {leetcode.slug(p.url) for t in plan.topics
                                        for p in t.problems}
                if missing:
                    raise DevQuestError("Add these to your plan first: "
                                        + ", ".join(sorted(missing)))
                today.set_own_set(conn, plan, slugs, day)
            else:
                today.set_problem_list(conn, plan, name, day)
        ui.say(f"Problem list: {today.problem_list(conn, plan)}")


@app.command("nudge")
def nudge_cmd(
    action: Annotated[str, typer.Argument(help="on or off. Nothing shows the state.")] = "",
) -> None:
    """An optional one-line reminder when you start Claude Code."""
    from . import nudge

    if action == "show":  # what Claude Code runs: silent unless there's something to say
        try:
            if words := nudge.line(now().date()):
                print(json.dumps({"systemMessage": words}))
        except Exception:  # a reminder must never get in the way of their work
            pass
    elif action == "off":
        nudge.turn_off(now())
        ui.say("The reminder is off.")
    elif action == "on":
        if not home.interactive():
            raise DevQuestError("Only you can turn this on. Run it in a terminal: quest nudge on")
        from . import app as game

        game.turn_on_reminder()
    elif action:
        raise DevQuestError("Use: quest nudge on, or quest nudge off.")
    else:
        ui.say(f"The reminder is {'on' if nudge.is_on() else 'off'}.")


@app.command("share")
def share_cmd(
    period: Annotated[str, typer.Option(help="day, week or month.")] = "week",
    learned: Annotated[str, typer.Option(help="One line about what you learned.")] = "",
    name: Annotated[str, typer.Option(help="Show this name on the card.")] = "",
) -> None:
    """Make an image and caption you can post yourself."""
    from . import share  # Pillow is only needed here

    if period not in share.PERIODS:
        raise DevQuestError("The period is day, week or month.")
    day = now().date()
    with db.session() as conn:
        need_plan(conn, day)
        card = share.gather(conn, period, day, learned, name)
    if card is None:
        ui.say(f"Nothing completed in this {period} yet, so there's no card to make.")
        return
    try:
        files = share.save_all(card)
    except OSError as error:
        raise DevQuestError(f"Couldn't save the card: {error}") from None
    ui.say(share.caption(card))
    ui.say()
    for file in files:
        ui.say(f"Image saved to {file}")
    if sys.stdin.isatty() and sys.stdout.isatty():  # only the player can pick where it goes
        from . import app

        app.post_card(card, files)


def run() -> None:
    ui.setup_streams()
    try:
        app()
    except DevQuestError as error:
        ui.say(str(error), style="red")
        raise SystemExit(1) from None
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    except SystemExit as done:
        if not done.code:  # Typer ends this way after a command that worked
            board.after_command(sys.argv[1:])
        raise

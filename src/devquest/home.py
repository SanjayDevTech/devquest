"""The home screen and its menu."""

import sys
from collections.abc import Callable
from datetime import date

import questionary
from prompt_toolkit.keys import Keys

from . import attempts, checks, messages, rules, stage, today, ui, update
from . import plan as plans


def level_lines(progress: rules.Progress, streak: int) -> list[str]:
    start = rules.total_xp_for_level(progress.level)
    end = progress.next_level_xp
    lines = [f"Level {progress.level} - {progress.medal}    Streak: {ui.plural(streak, 'day')}"]
    if end is None:
        lines.append(f"{ui.bar(1)}  {progress.xp} XP")
    else:
        lines.append(f"{ui.bar((progress.xp - start) / (end - start))}  "
                     f"{progress.xp} / {end} XP to level {progress.level + 1}")
    if progress.waiting_gate:
        lines.append(f"Pass a boss to reach level {progress.waiting_gate}. "
                     "Your XP is saved and will count then.")
    return lines


def ending_lines(journey: dict) -> list[str]:
    """The level 50 ending."""
    return [
        "",
        f"{ui.symbol('★', '*')} You reached level 50. The whole journey:",
        f"  Days active:      {journey['days_active']}",
        f"  Problems solved:  {journey['problems_solved']}",
        f"  Bosses passed:    {journey['bosses_passed']}",
        f"  Strongest topics: {', '.join(journey['strongest_topics']) or '-'}",
        "XP and streaks keep counting. There are no more levels and nothing resets.",
    ]


def dashboard(conn, day: date) -> bool:
    """Print the home screen. Returns False when there is no plan yet."""
    loaded = plans.load_active(conn, day)
    ui.say(f"DevQuest v{update.current()}", style="bold cyan")
    if loaded is None:
        ui.say("No plan yet. Run: quest")
        return False
    plan, sha = loaded
    progress = attempts.progress(conn)
    active = [d for d, xp in progress.xp_by_day.items() if xp > 0]
    away = bool(active) and (day - max(active)).days >= 2
    ui.say(messages.pick(conn, "comeback" if away else "greeting"))
    for line in level_lines(progress, attempts.streak(conn, day)):
        ui.say(line)
    if progress.level >= rules.MAX_LEVEL:
        for line in ending_lines(attempts.journey(conn)):
            ui.say(line)
    goal = ui.goal_line(plan, day)
    if goal:
        ui.say(goal)
    phase = plan.phase_on(day)
    ui.say()
    ui.say(f"Today's quests{f' - {phase.name}' if phase else ''}", style="bold")
    quests = today.ensure(conn, plan, sha, day)
    for number, quest in enumerate(quests, 1):
        ui.say(ui.quest_line(number, quest))
    if not quests:
        ui.say("  Nothing planned today.")
    due = attempts.due(conn, plan, day)
    if due:
        ui.say(f"  {ui.plural(len(due), 'review')} due")
    if attempts.boss_info(conn, plan, day)["due"]:
        ui.say("  A boss battle is ready: /quest-boss")
    check = checks.next_due(conn, day)
    if check and check <= day:
        ui.say("  A progress check is due: /quest-check")
    ui.say()
    ui.say(messages.pick(conn, "encouragement"), style="dim")
    return True


def interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def choose(message: str, choices: list[str]) -> str | None:
    """Arrow keys or number keys. Esc and Ctrl+C return None."""
    if stage.active:
        return stage.active.choose(message, choices)
    question = questionary.select(message, choices=choices, use_shortcuts=True)

    @question.application.key_bindings.add(Keys.Escape, eager=True)  # pyright: ignore
    def _leave(event) -> None:
        event.app.exit(result=None)

    try:
        return question.unsafe_ask()
    except (KeyboardInterrupt, EOFError):
        return None


def menu(actions: dict[str, Callable[[], None] | None]) -> str | None:
    """Show the menu until the user picks an action mapped to None, and return it."""
    while True:
        ui.say()
        picked = choose("What next?", list(actions))
        action = actions.get(picked) if picked else None
        if action is None:
            return picked
        ui.say()
        action()

"""`quest check`, `quest progress` and `quest report`."""

import json
from pathlib import Path
from typing import Annotated

import typer

from . import DevQuestError, checks, db, paths, report, ui

Json = Annotated[bool, typer.Option("--json", help="Machine-readable output.")]

check_app = typer.Typer(help="Save, skip or postpone a progress check.", no_args_is_help=True)


def _now():
    from .cli import now  # imported late: cli imports this module

    return now()


def _need_plan(conn, day):
    from .cli import need_plan

    return need_plan(conn, day)


@check_app.command("save")
def check_save(file: Annotated[Path, typer.Option(
        help="JSON with minutes, scores and answers.")]) -> None:
    """Save a finished progress check."""
    try:
        data = json.loads(paths.read_text(file))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise DevQuestError(f"Can't read the check file as UTF-8 JSON: {file}") from None
    day = _now().date()
    with db.session() as conn:
        _need_plan(conn, day)
        checks.save(conn, data, day)
        due = checks.next_due(conn, day)
    ui.say(f"Progress check saved. The next one is due on {due}.")


@check_app.command("skip")
def check_skip() -> None:
    """Skip the check that is due."""
    day = _now().date()
    with db.session() as conn:
        _need_plan(conn, day)
        checks.skip(conn, day)
        due = checks.next_due(conn, day)
    ui.say(f"Check skipped. The next one is due on {due}.")


@check_app.command("postpone")
def check_postpone(days: Annotated[int, typer.Option(
        help="How many days to put it off.")] = checks.POSTPONE_DAYS) -> None:
    """Put the check off for a few days."""
    day = _now().date()
    with db.session() as conn:
        _need_plan(conn, day)
        until = checks.postpone(conn, day, days)
    ui.say(f"Check postponed to {until}.")


def progress_cmd(as_json: Json = False) -> None:
    """Compare your progress checks over time."""
    day = _now().date()
    with db.session() as conn:
        _need_plan(conn, day)
        result = report.compare_checks(checks.done_checks(conn), checks.history(conn))
        due = checks.next_due(conn, day)
        asked = checks.questions(conn)
        next_kind = checks.kind(conn)
    if as_json:
        ui.emit_json({
            "next_check": due, "due_now": due is not None and due <= day,
            "next_kind": next_kind,
            "skills": list(dict.fromkeys(q["skill"] for q in asked)),
            "asked": asked, "comparison": result,
        })
        return
    for line in report.check_lines(result):
        ui.say(line)
    ui.say(f"Next check: {'due now' if due <= day else due}")


def report_cmd(
    period: Annotated[str, typer.Option(help="week, month or all.")] = "week",
    save: Annotated[Path | None, typer.Option(help="Also write the report to a .md file.")] = None,
    as_json: Json = False,
) -> None:
    """Show the progress report."""
    if period not in report.PERIOD_DAYS:
        raise DevQuestError("The period is week, month or all.")
    day = _now().date()
    with db.session() as conn:
        _need_plan(conn, day)
        result = checks.build_report(conn, period, day)
    if save:
        try:
            paths.write_text(save, "\n".join(report.lines(result)) + "\n")
        except OSError as error:
            raise DevQuestError(f"Can't write {save}: {error.strerror}") from None
    if as_json:
        ui.emit_json(result)
        return
    for line in report.lines(result):
        if line.startswith("#"):
            ui.say(line.lstrip("# "), style="bold")
        else:
            ui.say(line)
    if save:
        ui.say(f"\nSaved to {save.resolve()}")


def register(app: typer.Typer) -> None:
    app.add_typer(check_app, name="check")
    app.command("progress")(progress_cmd)
    app.command("report")(report_cmd)

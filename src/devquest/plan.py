"""Load, check, compare and apply plans."""

import hashlib
import json
import re
import sqlite3
import tomllib
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import NoReturn

from . import DevQuestError, catalog, db, paths, rules

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DIFFICULTIES = ("easy", "medium", "hard")
DATE_STATUSES = ("none", "tentative", "fixed")
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


class PlanError(DevQuestError):
    """A plan that can't be used. The message names the problem."""


@dataclass(frozen=True)
class Task:
    id: str
    title: str
    proof: str
    xp: int
    xp_hints: int
    schedule: str = "daily"
    weekdays: tuple[str, ...] = ()
    areas: tuple[str, ...] = ()
    count: int = 1


@dataclass(frozen=True)
class Problem:
    id: str
    title: str
    difficulty: str
    url: str


@dataclass(frozen=True)
class Topic:
    id: str
    title: str
    area: str
    problems: tuple[Problem, ...] = ()
    resources: tuple[tuple[str, str], ...] = ()  # (title, url) the player shared


@dataclass(frozen=True)
class Phase:
    name: str
    start: date
    end: date
    focus: tuple[str, ...] = ()
    tasks: tuple[str, ...] = ()


@dataclass(frozen=True)
class Plan:
    name: str
    background: str = ""
    fun: bool = True
    goal: str = ""
    goal_date: date | None = None
    date_status: str = "none"
    intervals: tuple[int, ...] = (1, 3, 7, 14)
    xp: dict[str, int] = field(default_factory=dict)
    tasks: tuple[Task, ...] = ()
    topics: tuple[Topic, ...] = ()
    phases: tuple[Phase, ...] = ()
    boss_every_days: int = 7

    def task(self, task_type: str) -> Task | None:
        """The rules for a task type, including built-in ones the plan doesn't list."""
        for task in self.tasks:
            if task.id == task_type:
                return task
        if task_type == "boss":
            return Task("boss", "Boss", "summary", rules.BOSS_PASSED_XP, rules.BOSS_PASSED_XP)
        if task_type not in rules.DEFAULT_XP:
            return None
        xp, xp_hints = rules.DEFAULT_XP[task_type]
        if task_type in self.xp:
            xp = xp_hints = self.xp[task_type]
        proof = "code" if task_type in ("leetcode", "build") else "summary"
        return Task(task_type, task_type.title(), proof, xp, xp_hints)

    def phase_on(self, day: date) -> Phase | None:
        """The phase covering a day. The shortest wins, so a one-day phase can sit in a week."""
        covering = [(p.end - p.start, -i, p) for i, p in enumerate(self.phases)
                    if p.start <= day <= p.end]
        return min(covering)[2] if covering else None

    def topic(self, topic_id: str) -> Topic | None:
        return next((t for t in self.topics if t.id == topic_id), None)


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:64] or "item"


def topic_slug(name: str) -> str:
    """The id for a topic the player names. Refused when none can be made from it."""
    if not re.search(r"[A-Za-z0-9]", name):
        raise PlanError("Give the topic a name with some letters a-z or digits in it.")
    return slugify(name)


def _fail(where: str, problem: str) -> NoReturn:
    raise PlanError(f"{where}: {problem}")


def _keys(table: object, allowed: set[str], where: str) -> dict:
    if not isinstance(table, dict):
        _fail(where, "must be a table")
    unknown = sorted(set(table) - allowed)
    if unknown:
        _fail(where, f"unknown setting '{unknown[0]}'. Allowed: {', '.join(sorted(allowed))}")
    return table


def _tables(value: object, where: str) -> list:
    if not isinstance(value, list):
        _fail(where, "must be a list of tables")
    return value


def _text(table: dict, key: str, where: str, default: str | None = None) -> str:
    value = table.get(key, default)
    if value is None:
        _fail(where, f"'{key}' is missing")
    if not isinstance(value, str):
        _fail(where, f"'{key}' must be text")
    if default is None and not value.strip():
        _fail(where, f"'{key}' must not be empty")
    return value


def _strings(table: dict, key: str, where: str) -> tuple[str, ...]:
    value = table.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        _fail(where, f"'{key}' must be a list of text")
    return tuple(value)


def _int(value: object, low: int, high: int, where: str, key: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
        _fail(where, f"'{key}' must be a whole number from {low} to {high}")
    return value


def _date(value: object, where: str, key: str) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    _fail(where, f"'{key}' must be a date like YYYY-MM-DD")


def _slug(table: dict, where: str) -> str:
    value = _text(table, "id", where)
    if not SLUG.match(value):
        _fail(where, f"id '{value}' may only use lower-case letters, digits and hyphens")
    return value


def _unique(ids: list[str], what: str) -> None:
    seen: set[str] = set()
    for item in ids:
        if item in seen:
            _fail(what, f"the id '{item}' is used twice")
        seen.add(item)


def _task(raw: object, number: int) -> Task:
    where = f"tasks #{number}"
    raw = _keys(raw, {"id", "title", "proof", "xp", "xp_hints", "schedule", "weekdays",
                      "areas", "count"}, where)
    task_id = _slug(raw, where)
    where = f"task '{task_id}'"
    if task_id in rules.BUILTIN_TYPES:
        _fail(where, "that id is built in. Set its XP under [xp] instead (boss XP is fixed)")
    default_proof = {"leetcode": "code", "build": "code", "concept": "summary"}.get(task_id)
    proof = _text(raw, "proof", where, default_proof)
    if proof not in rules.PROOF_TYPES:
        _fail(where, f"proof must be one of: {', '.join(rules.PROOF_TYPES)}")
    if task_id in ("leetcode", "build") and proof not in rules.CODE_PROOFS:
        _fail(where, "leetcode and build tasks need code proof: code, commit, test or file")
    if task_id == "concept" and proof != "summary":
        _fail(where, "concept tasks use proof = \"summary\"")
    base, hinted = rules.DEFAULT_XP.get(task_id, (None, None))
    if "xp" in raw:
        base, hinted = raw["xp"], raw["xp"] if task_id != "leetcode" else hinted
    if base is None:
        _fail(where, "'xp' is missing")
    base = _int(base, rules.TASK_XP_MIN, rules.TASK_XP_MAX, where, "xp")
    hinted = _int(raw.get("xp_hints", min(hinted or base, base)),
                  rules.TASK_XP_MIN, rules.TASK_XP_MAX, where, "xp_hints")
    schedule = _text(raw, "schedule", where, "daily")
    if schedule not in ("daily", "weekly", "weekdays"):
        _fail(where, "schedule must be daily, weekly or weekdays")
    weekdays = _strings(raw, "weekdays", where)
    if any(day not in WEEKDAYS for day in weekdays):
        _fail(where, f"weekdays must be from: {', '.join(WEEKDAYS)}")
    if schedule == "weekdays" and not weekdays:
        _fail(where, "schedule = \"weekdays\" needs a weekdays list")
    return Task(task_id, _text(raw, "title", where), proof, base, hinted, schedule, weekdays,
                _strings(raw, "areas", where), _int(raw.get("count", 1), 1, 5, where, "count"))


def _topic(raw: object, number: int) -> Topic:
    where = f"topics #{number}"
    raw = _keys(raw, {"id", "title", "area", "problems", "resources"}, where)
    topic_id = _slug(raw, where)
    where = f"topic '{topic_id}'"
    problems = []
    for index, item in enumerate(_tables(raw.get("problems", []), where), 1):
        spot = f"{where} problem #{index}"
        item = _keys(item, {"id", "title", "difficulty", "url"}, spot)
        title = _text(item, "title", spot)
        difficulty = _text(item, "difficulty", spot)
        if difficulty not in DIFFICULTIES:
            _fail(spot, "difficulty must be easy, medium or hard")
        url = _text(item, "url", spot)
        if not url.startswith(("https://", "http://")):
            _fail(spot, "url must start with http:// or https://")
        item_id = _slug(item, spot) if "id" in item else slugify(title)
        problems.append(Problem(item_id, title, difficulty, url))
    _unique([p.id for p in problems], f"{where} problems")
    title, area = _text(raw, "title", where), _text(raw, "area", where)
    if not problems:
        problems = [Problem(slugify(p["title"]), p["title"], p["difficulty"], p["url"])
                    for p in catalog.problems(topic_id, title, area)]
    links = []
    for index, item in enumerate(_tables(raw.get("resources", []), where), 1):
        spot = f"{where} resource #{index}"
        item = _keys(item, {"title", "url"}, spot)
        url = _text(item, "url", spot)
        if not url.startswith(("https://", "http://")):
            _fail(spot, "url must start with http:// or https://")
        links.append((_text(item, "title", spot), url))
    return Topic(topic_id, title, area, tuple(problems), tuple(links))


def _phase(raw: object, number: int, task_ids: set[str]) -> Phase:
    where = f"phases #{number}"
    raw = _keys(raw, {"name", "start", "end", "focus", "tasks"}, where)
    name = _text(raw, "name", where)
    where = f"phase '{name}'"
    for key in ("start", "end"):
        if key not in raw:
            _fail(where, f"'{key}' is missing")
    start, end = _date(raw["start"], where, "start"), _date(raw["end"], where, "end")
    if end < start:
        _fail(where, "it ends before it starts")
    tasks = _strings(raw, "tasks", where)
    missing = [t for t in tasks if t not in task_ids]
    if missing:
        _fail(where, f"task '{missing[0]}' is not defined under [[tasks]]")
    return Phase(name, start, end, _strings(raw, "focus", where), tasks)


def parse(text: str) -> Plan:
    """Read plan TOML, or raise PlanError naming the first problem."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise PlanError(f"The file isn't valid TOML: {error}") from None
    _keys(data, {"name", "background", "fun", "goal", "review", "xp", "tasks", "topics",
                 "phases", "boss"}, "plan")
    name = _text(data, "name", "plan")
    fun = data.get("fun", True)
    if not isinstance(fun, bool):
        _fail("plan", "'fun' must be true or false")

    goal = _keys(data.get("goal", {}), {"text", "date", "date_status"}, "goal")
    goal_date = _date(goal["date"], "goal", "date") if goal.get("date") else None
    status = _text(goal, "date_status", "goal", "tentative" if goal_date else "none")
    if status not in DATE_STATUSES:
        _fail("goal", "date_status must be none, tentative or fixed")
    if status == "none" and goal_date:
        _fail("goal", "date_status is none, so remove the date or make it tentative")
    if status != "none" and not goal_date:
        _fail("goal", f"date_status is {status}, so a date is needed")

    review = _keys(data.get("review", {}), {"intervals"}, "review")
    intervals = review.get("intervals", [1, 3, 7, 14])
    if not isinstance(intervals, list) or not intervals:
        _fail("review", "intervals must be a list of day counts")
    for value in intervals:
        _int(value, 1, 365, "review", "intervals")
    if intervals != sorted(intervals):
        _fail("review", "intervals must go from shortest to longest")

    xp = _keys(data.get("xp", {}), {"duel", "review", "learned"}, "xp")
    for key, value in xp.items():
        _int(value, rules.TASK_XP_MIN, rules.TASK_XP_MAX, "xp", key)

    boss = _keys(data.get("boss", {}), {"every_days"}, "boss")
    every = _int(boss.get("every_days", 7), 1, 60, "boss", "every_days")

    tasks = tuple(_task(t, i) for i, t in enumerate(_tables(data.get("tasks", []), "tasks"), 1))
    if not tasks:
        _fail("tasks", "the plan needs at least one [[tasks]] entry")
    _unique([t.id for t in tasks], "tasks")
    topics = tuple(
        _topic(t, i) for i, t in enumerate(_tables(data.get("topics", []), "topics"), 1))
    _unique([t.id for t in topics], "topics")
    phases = tuple(
        _phase(p, i, {t.id for t in tasks})
        for i, p in enumerate(_tables(data.get("phases", []), "phases"), 1))

    return Plan(name, _text(data, "background", "plan", ""), fun,
                _text(goal, "text", "goal", ""), goal_date, status, tuple(intervals), dict(xp),
                tasks, topics, phases, every)


def shift_phases(old: Plan, new: Plan, text: str, today: date) -> tuple[str, list[str]]:
    """Move later phases along with a moved goal date.

    Only phases that haven't started and whose dates weren't edited are moved.
    Returns the new plan text and a line describing each move.
    """
    if not old.goal_date or not new.goal_date or old.goal_date == new.goal_date:
        return text, []
    delta = new.goal_date - old.goal_date
    unchanged = {(p.name, p.start, p.end) for p in old.phases}
    moving = {i: p for i, p in enumerate(new.phases)
              if p.start > today and (p.name, p.start, p.end) in unchanged}
    if not moving:
        return text, []
    pieces = re.split(r"(?m)^(?=[ \t]*\[)", text)
    index = -1
    for n, piece in enumerate(pieces):
        if piece.lstrip().startswith("[[phases]]"):
            index += 1
            if index in moving:
                phase = moving[index]
                for key, value in (("start", phase.start), ("end", phase.end)):
                    pieces[n] = re.sub(
                        rf"(?m)^([ \t]*{key}[ \t]*=[ \t]*)([\"']?)\d{{4}}-\d{{2}}-\d{{2}}\2",
                        rf"\g<1>\g<2>{value + delta}\g<2>", pieces[n], count=1)
    shifted = "".join(pieces)
    moved = parse(shifted).phases
    lines = []
    for i, phase in moving.items():
        if moved[i].start != phase.start + delta or moved[i].end != phase.end + delta:
            raise PlanError(
                "The goal date moved, but the later phase dates couldn't be updated. "
                "Write each phase as its own [[phases]] block with start and end lines.")
        lines.append(f"Phase '{phase.name}' moves to {moved[i].start} - {moved[i].end}")
    return shifted, lines


def diff(old: Plan | None, new: Plan) -> list[str]:
    """Plain lines saying what applying `new` would change."""
    if old is None:
        return [f"New plan '{new.name}': {len(new.tasks)} task types, "
                f"{len(new.topics)} topics, {len(new.phases)} phases"]
    lines: list[str] = []
    for label, before, after in (
        ("Name", old.name, new.name),
        ("Background", old.background, new.background),
        ("Goal", old.goal, new.goal),
        ("Goal date", old.goal_date or "none", new.goal_date or "none"),
        ("Date status", old.date_status, new.date_status),
        ("Review intervals", list(old.intervals), list(new.intervals)),
        ("Animations", old.fun, new.fun),
        ("XP", old.xp, new.xp),
        ("Days between bosses", old.boss_every_days, new.boss_every_days),
    ):
        if before != after:
            lines.append(f"{label}: {before} -> {after}")
    for what, before_items, after_items, gone in (
        ("Task", old.tasks, new.tasks, "removed"),
        ("Topic", old.topics, new.topics, "archived (history kept)"),
    ):
        before_map = {i.id: i for i in before_items}
        after_map = {i.id: i for i in after_items}
        lines += [f"{what} added: {i}" for i in after_map if i not in before_map]
        lines += [f"{what} {gone}: {i}" for i in before_map if i not in after_map]
        lines += [f"{what} changed: {i}" for i in after_map
                  if i in before_map and after_map[i] != before_map[i]]
    before_phases = {p.name: p for p in old.phases}
    after_phases = {p.name: p for p in new.phases}
    for name, phase in after_phases.items():
        if before_phases.get(name) != phase:
            word = "changed" if name in before_phases else "added"
            lines.append(f"Phase {word}: {name} ({phase.start} - {phase.end})")
    lines += [f"Phase removed: {n}" for n in before_phases if n not in after_phases]
    return lines


# --- Stored plan versions ---------------------------------------------------


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def latest(conn: sqlite3.Connection) -> sqlite3.Row | None:
    """The newest applied version, even if it only starts tomorrow."""
    return conn.execute(
        "SELECT * FROM plan_versions ORDER BY applied_at DESC, id DESC LIMIT 1").fetchone()


def active_row(conn: sqlite3.Connection, today: date) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM plan_versions WHERE effective_from <= ? "
        "ORDER BY applied_at DESC, id DESC LIMIT 1", (today.isoformat(),)).fetchone()


def by_sha(conn: sqlite3.Connection, plan_sha: str) -> Plan | None:
    row = conn.execute(
        "SELECT toml FROM plan_versions WHERE sha = ? ORDER BY id DESC LIMIT 1",
        (plan_sha,)).fetchone()
    return parse(row["toml"]) if row else None


def sync_topics(conn: sqlite3.Connection, plan: Plan, today: date) -> None:
    """Match the topics table to a plan: add, rename, archive and restore.

    Topics the user added themselves are never archived.
    """
    for topic in plan.topics:
        conn.execute(
            "INSERT INTO topics (id, title, area, source, created_on) "
            "VALUES (?, ?, ?, 'plan', ?) ON CONFLICT (id) DO UPDATE SET "
            "title = excluded.title, area = excluded.area, archived_on = NULL",
            (topic.id, topic.title, topic.area, today.isoformat()))
    ids = [t.id for t in plan.topics]
    marks = ",".join("?" * len(ids))
    conn.execute(
        "UPDATE topics SET archived_on = ? WHERE source = 'plan' AND archived_on IS NULL "
        f"AND id NOT IN ({marks})", (today.isoformat(), *ids))


def load_active(conn: sqlite3.Connection, today: date) -> tuple[Plan, str] | None:
    """The plan in force today and its sha, with the topic list brought up to date."""
    row = active_row(conn, today)
    if row is None:
        return None
    plan = parse(row["toml"])
    if db.get_meta(conn, "topics_sha") != row["sha"]:
        sync_topics(conn, plan, today)
        db.set_meta(conn, "topics_sha", row["sha"])
    return plan, row["sha"]


@dataclass
class Change:
    plan: Plan
    text: str
    lines: list[str]


def prepare(conn: sqlite3.Connection, text: str, today: date) -> Change:
    """Check a new plan and describe what it would change. Saves nothing."""
    text = text.replace("\r\n", "\n")
    new = parse(text)
    current = latest(conn)
    old = parse(current["toml"]) if current else None
    moves: list[str] = []
    if old:
        text, moves = shift_phases(old, new, text, today)
        new = parse(text)
    return Change(new, text, diff(old, new) + moves)


def apply(conn: sqlite3.Connection, change: Change, today: date, now: datetime,
          use_today: bool) -> date:
    """Save a checked plan, back up the old file and return the day it starts."""
    current = latest(conn)
    start = today if use_today or current is None else today + timedelta(days=1)
    if current is not None:
        stamp = now.strftime("%Y%m%d-%H%M%S-%f")
        paths.write_text(paths.backups() / f"plan-{stamp}.toml", current["toml"])
        on_disk = paths.plan_file()
        if on_disk.exists() and paths.read_text(on_disk) not in (current["toml"], change.text):
            paths.write_text(paths.backups() / f"plan-{stamp}-edited.toml",
                             paths.read_text(on_disk))
    conn.execute(
        "INSERT INTO plan_versions (sha, toml, applied_at, effective_from) VALUES (?, ?, ?, ?)",
        (sha(change.text), change.text, now.isoformat(), start.isoformat()))
    paths.write_text(paths.plan_file(), change.text)
    if start == today:
        sync_topics(conn, change.plan, today)
        db.set_meta(conn, "topics_sha", sha(change.text))
        # Re-pick today's unfinished tasks under the new plan.
        conn.execute("DELETE FROM daily_tasks WHERE day = ? AND attempt_id IS NULL",
                     (today.isoformat(),))
    return start


def add_today(conn: sqlite3.Connection, found: list[dict], today: date, now: datetime) -> None:
    """Add problems to today's plan, and to a change still waiting for tomorrow."""
    def save(text: str, when: datetime, use_today: bool) -> None:
        text = add_problems(text, found)
        apply(conn, Change(parse(text), text, []), today, when, use_today)

    newest, active = latest(conn), active_row(conn, today)
    save(active["toml"], now, True)
    if newest["effective_from"] > today.isoformat():
        save(newest["toml"], now + timedelta(microseconds=1), False)


def add_problems(text: str, found: list[dict]) -> str:
    """The plan file with these problems added to their topics, making topics that are missing.

    Each item holds topic (an id), title, difficulty and url.
    """
    plan = parse(text)
    area = next((t.area for t in plan.topics if t.problems), "LeetCode")
    new: dict[str, list[dict]] = {}
    for item in found:
        planned = plan.topic(item["topic"])
        taken = planned.problems if planned else ()
        added = new.setdefault(item["topic"], [])
        if not any(p.url.rstrip("/") == item["url"].rstrip("/")
                   or p.id == slugify(item["title"]) for p in taken) \
                and slugify(item["title"]) not in {slugify(a["title"]) for a in added}:
            added.append(item)

    head, blocks = _sections(text)
    for index, block in enumerate(blocks):
        if not block.startswith("[[topics]]"):
            continue
        topic_id = tomllib.loads(block)["topics"][0].get("id")
        added = new.pop(topic_id, [])
        if not added:
            continue
        # Written out whole: the problems may have been a list on one line, or built in.
        topic = plan.topic(topic_id)
        kept = [{"title": p.title, "difficulty": p.difficulty, "url": p.url}
                for p in topic.problems]
        blocks[index] = _topic_block(topic.id, topic.title, topic.area, kept + added,
                                     topic.resources)
    for topic_id, added in new.items():
        if added:
            name = topic_id.replace("-", " ").capitalize()
            blocks.append(_topic_block(topic_id, name, area, added))
    return _joined(head, blocks)


def tailor(text: str, add: list[dict], remove: list[str], tasks: list[str], goal: str,
           day: date | None) -> str:
    """A template fitted to one person: topics in and out, daily tasks, goal and date."""
    head, blocks = _sections(text)
    have = {t.id for t in parse(text).topics}
    fresh = {}
    for item in add:
        topic_id = slugify(str(item.get("title", "")))
        name, area = (" ".join(str(item.get(k, "")).split())[:80] for k in ("title", "area"))
        if name and area and topic_id not in have:
            fresh[topic_id] = _topic_block(topic_id, name, area)
    areas = {tomllib.loads(b)["topics"][0]["area"] for b in fresh.values()} - {"LeetCode"}
    offered = [tomllib.loads(b)["tasks"][0]["id"] for b in blocks if b.startswith("[[tasks]]")]
    tasks = [t for t in offered if t in tasks] or offered  # never leave a day empty
    kept = []
    for block in blocks:
        if block.startswith("[[topics]]"):
            if tomllib.loads(block)["topics"][0]["id"] in remove:
                continue
        elif block.startswith("[[tasks]]"):
            task = tomllib.loads(block)["tasks"][0]
            if task["id"] not in tasks:
                continue
            if areas and task["id"] != "leetcode" and task.get("areas"):
                line = json.dumps([*task["areas"], *sorted(areas - set(task["areas"]))],
                                  ensure_ascii=False)
                block = re.sub(r"(?m)^areas = .*$", lambda _, x=line: f"areas = {x}", block)
        elif block.startswith("[goal]"):
            old = tomllib.loads(block)["goal"]
            words = " ".join(goal.split())[:300] or old.get("text", "")
            when = day or old.get("date")
            block = "\n".join(["[goal]", f"text = {_quoted(words)}",
                                *([f'date = "{when}"', 'date_status = "tentative"'] if when
                                  else ['date_status = "none"']), ""])
        kept.append(block)
    return _joined(head, [*kept, *fresh.values()])


def _quoted(value: str) -> str:
    return json.dumps(value.replace("\x7f", ""), ensure_ascii=False)


def _sections(text: str) -> tuple[str, list[str]]:
    """What comes before the first table, then each table with its own sub-tables."""
    lines = text.replace("\r\n", "\n").split("\n")
    starts = [i for i, line in enumerate(lines) if line.startswith("[")
              and not re.match(r"\[\[?(topics|tasks)\.", line)]
    if not starts:
        return "\n".join(lines), []
    ends = [*starts[1:], len(lines)]
    return ("\n".join(lines[:starts[0]]),
            ["\n".join(lines[a:b]) for a, b in zip(starts, ends, strict=True)])


def _joined(head: str, blocks: list[str]) -> str:
    return "\n\n".join(part.strip("\n") for part in (head, *blocks) if part.strip()) + "\n"


def _topic_block(topic_id: str, title: str, area: str, problems: list[dict] | tuple = (),
                 resources: tuple = ()) -> str:
    lines = ["[[topics]]", f"id = {_quoted(topic_id)}", f"title = {_quoted(title)}",
             f"area = {_quoted(area)}"]
    for item in problems:
        lines += ["[[topics.problems]]", f"title = {_quoted(item['title'])}",
                  f"difficulty = {_quoted(item['difficulty'])}", f"url = {_quoted(item['url'])}"]
    for name, url in resources:
        lines += ["[[topics.resources]]", f"title = {_quoted(name)}", f"url = {_quoted(url)}"]
    return "\n".join(lines)

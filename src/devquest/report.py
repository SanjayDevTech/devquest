"""Progress report and check comparison.

Pure functions only: no database, terminal or system clock. Terminal, `--save`
and `--json` output all come from the same result. Results are judged by how
attempts went, never by XP, level or streak.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

VALUE = {"pass": 1.0, "partial": 0.5, "miss": 0.0}
PERIOD_DAYS = {"week": 7, "month": 30, "all": 30}
MIN_ATTEMPTS = 5
FLAT_POINTS = 10
MEMORY_DAYS = 7
CHECK_STEP = 0.5  # a change in a 0-5 check score that counts
NOT_ENOUGH = "not enough data yet"


@dataclass(frozen=True)
class Attempt:
    day: date
    task_type: str
    result: str
    topic: str = ""
    item: str = ""
    area: str = ""
    difficulty: str = ""
    hints: int = 0
    minutes: int = 0
    score: float | None = None
    covered: tuple[str, ...] = ()
    gaps: tuple[str, ...] = ()


@dataclass(frozen=True)
class Check:
    day: date
    scores: dict[str, float]
    minutes: int = 0


def periods(kind: str, today: date, first: date | None) -> tuple[tuple, tuple] | None:
    """`((start, end), (previous start, previous end))`, or None without enough history.

    `all` compares the first 30 days with the latest 30, once there are 60.
    """
    length = PERIOD_DAYS[kind]
    current = (today - timedelta(days=length - 1), today)
    if kind == "all":
        if first is None or (today - first).days + 1 < 2 * length:
            return None
        return current, (first, first + timedelta(days=length - 1))
    return current, (current[0] - timedelta(days=length), current[0] - timedelta(days=1))


def split_first_tries(attempts: Sequence[Attempt]) -> list[tuple[Attempt, bool]]:
    """Pair each attempt, oldest first, with whether it was a first try.

    A repeat is the same topic, problem and type seen before. Every review is a repeat.
    """
    seen: set[tuple[str, str, str]] = set()
    found = []
    for a in attempts:
        key = (a.topic, a.item, a.task_type)
        found.append((a, a.task_type != "review" and key not in seen))
        seen.add(key)
    return found


def recalls(attempts: Sequence[Attempt]) -> list[Attempt]:
    """Attempts made 7 or more days after the last time the same item was practised."""
    last: dict[tuple[str, str], date] = {}
    found = []
    for a in attempts:
        if not a.topic:
            continue
        key = (a.topic, a.item)
        if key in last and (a.day - last[key]).days >= MEMORY_DAYS:
            found.append(a)
        last[key] = a.day
        for topic in a.gaps:
            last[(topic, "")] = a.day
    return found


def percent(values: Sequence[float]) -> int | None:
    """The average as a percentage, or None with fewer than 5 values."""
    if len(values) < MIN_ATTEMPTS:
        return None
    return round(100 * sum(values) / len(values))


def mark(now: float | None, before: float | None, step: float = FLAT_POINTS) -> str:
    if now is None or before is None:
        return NOT_ENOUGH
    if now - before >= step:
        return "up"
    if before - now >= step:
        return "down"
    return "flat"


def _mean(values: Sequence[float]) -> float | None:
    return round(sum(values) / len(values), 1) if len(values) >= MIN_ATTEMPTS else None


def _inside(span: tuple[date, date] | None, attempts):
    return [a for a in attempts if span and span[0] <= a.day <= span[1]]


def _is_problem(a: Attempt) -> bool:
    return a.task_type == "leetcode" or (a.task_type == "review" and bool(a.item))


def _by_skill(tries, current, previous) -> list[dict]:
    areas = dict.fromkeys(a.area for a, _ in tries if a.area and a.task_type != "boss")
    rows = []
    for area in areas:
        row: dict = {"skill": area}
        for name, span in (("now", current), ("before", previous)):
            inside = [(a, first) for a, first in tries if a.area == area
                      and a.task_type != "boss" and span and span[0] <= a.day <= span[1]]
            firsts = [VALUE[a.result] for a, first in inside if first]
            repeats = [VALUE[a.result] for a, first in inside if not first]
            row[name] = {"first_tries": len(firsts), "first_try_percent": percent(firsts),
                         "repeats": len(repeats), "repeat_percent": percent(repeats)}
        row["mark"] = mark(row["now"]["first_try_percent"], row["before"]["first_try_percent"])
        rows.append(row)
    return rows


def _unaided(attempts) -> int | None:
    problems = [a for a in attempts if _is_problem(a)]
    if len(problems) < MIN_ATTEMPTS:
        return None
    return sum(1 for a in problems if a.result == "pass" and a.hints == 0)


def _by_difficulty(now, before) -> list[dict]:
    rows = []
    for difficulty in ("easy", "medium", "hard"):
        groups = [[a for a in part if _is_problem(a) and a.difficulty == difficulty]
                  for part in (now, before)]
        if not any(groups):
            continue
        rows.append({
            "difficulty": difficulty,
            "hints": _mean([a.hints for a in groups[0]]),
            "hints_before": _mean([a.hints for a in groups[1]]),
            "minutes": _mean([a.minutes for a in groups[0] if a.minutes]),
            "minutes_before": _mean([a.minutes for a in groups[1] if a.minutes]),
        })
    return rows


def _memory(found: list[Attempt]) -> dict:
    return {
        "attempts": len(found),
        "percent": percent([VALUE[a.result] for a in found]),
        "topics": sorted({a.topic for a in found if a.result == "pass"}),
    }


def weak_to_strong(attempts: Sequence[Attempt]) -> list[str]:
    """Topics with 5+ attempts, first three under 50% and last three at 80% or more."""
    results: dict[str, list[float]] = {}
    for a in attempts:
        if a.topic:
            results.setdefault(a.topic, []).append(VALUE[a.result])
        for topic in a.gaps:
            results.setdefault(topic, []).append(0.0)
    return [topic for topic, values in results.items()
            if len(values) >= MIN_ATTEMPTS
            and sum(values[:3]) / 3 < 0.5 and sum(values[-3:]) / 3 >= 0.8]


def _by_activity(attempts, current: tuple[date, date]) -> list[dict]:
    later: dict[str, list[float]] = {}
    for index, a in enumerate(attempts):
        if a.task_type == "review":
            continue
        for topic, item in [(a.topic, a.item)] if a.topic else [(t, "") for t in a.covered]:
            review = next((b for b in attempts[index + 1:] if b.task_type == "review"
                           and b.topic == topic and (b.item == item or not a.topic)), None)
            if review:
                later.setdefault(a.task_type, []).append(VALUE[review.result])
    rows = []
    for kind in dict.fromkeys(a.task_type for a in attempts):
        inside = [a for a in _inside(current, attempts) if a.task_type == kind]
        rows.append({"type": kind, "attempts": len(inside),
                     "minutes": sum(a.minutes for a in inside),
                     "later_reviews": len(later.get(kind, [])),
                     "remembered_percent": percent(later.get(kind, []))})
    return rows


def compare_checks(checks: Sequence[Check], attempts: Sequence[Attempt] = ()) -> dict:
    """Compare progress checks, oldest first, plus hints and 7-day memory."""
    hints = [a.hints for a in attempts if _is_problem(a)]
    result: dict = {
        "count": len(checks),
        "checks": [{"day": c.day.isoformat(), "scores": c.scores, "minutes": c.minutes}
                   for c in checks],
        "skills": [],
        "hints_per_problem": _mean(hints),
        "memory": _memory(recalls(attempts)),
        "improved": [], "not_improved": [], "suggestion": None,
    }
    if not checks:
        result["verdict"] = "No progress check yet. Run /quest-check to set your baseline."
        return result
    latest = checks[-1]
    for skill, score in latest.scores.items():
        start = next((c for c in checks[:-1] if skill in c.scores), None)
        if start is None:
            continue
        row = {"skill": skill, "first": start.scores[skill], "latest": score,
               "mark": mark(score, start.scores[skill], CHECK_STEP)}
        result["skills"].append(row)
        result["improved" if row["mark"] == "up" else "not_improved"].append(skill)
    rows = result["skills"]
    if not rows:
        result["verdict"] = ("Too little data to judge: it takes two checks on the same skills."
                             if len(checks) < 2 else
                             "Too little data to judge: no skill was checked twice.")
        return result
    change = sum(r["latest"] - r["first"] for r in rows) / len(rows)
    weakest = min(rows, key=lambda r: (r["latest"] - r["first"], r["latest"]))["skill"]
    if change >= CHECK_STEP:
        result["verdict"] = f"Clear improvement: up {change:.1f} points out of 5 on average."
    else:
        result["verdict"] = f"No clear improvement yet ({change:+.1f} points out of 5 on average)."
        result["suggestion"] = (f"One change to try: make your next few quests about {weakest}, "
                                "and review each miss the next day.")
    return result


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _summary(skills: list[dict], improving: dict) -> list[str]:
    """Three plain sentences: what improved, what didn't, what to do next."""
    up = [r["skill"] for r in skills if r["mark"] == "up"]
    down = [r["skill"] for r in skills if r["mark"] == "down"]
    flat = [r["skill"] for r in skills if r["mark"] == "flat"]
    gains = [f"your first tries got better in {_join(up)}"] if up else []
    unaided, before = improving["without_hints"], improving["without_hints_before"]
    if unaided is not None and before is not None and unaided > before:
        gains.append("you solved more problems without hints")
    if improving["weak_to_strong"]:
        gains.append(f"{_join(improving['weak_to_strong'])} went from weak to strong")
    judged = bool(up or down or flat) or (unaided is not None and before is not None)

    if gains:
        text = "; ".join(gains)
        first = f"Improved: {text}."
    elif judged:
        first = "You're not improving yet, and it's better to know that now than later."
    else:
        first = "There's not enough data yet to say what improved."

    stuck = ([f"{_join(down)} went down"] if down else []) + (
        [f"{_join(flat)} stayed flat"] if flat else [])
    if stuck:
        second = f"Not improved: {'; '.join(stuck)}."
    elif judged:
        second = "No skill with enough data went down or stayed flat."
    else:
        second = "Nor is there enough to say what didn't."

    if down or flat:
        third = f"Next, spend your next few quests on {(down or flat)[0]} and review each miss."
    elif up:
        third = "Next, keep the same routine and try harder questions where you went up."
    else:
        third = "Next, keep logging: each skill needs 5 first tries in both periods."
    return [first, second, third]


def build(kind: str, today: date, attempts: Sequence[Attempt], checks: Sequence[Check],
          streak: int = 0, titles: dict[str, str] | None = None) -> dict:
    """The whole report. `attempts` are oldest first."""
    attempts = [a for a in attempts if a.day <= today]
    titles = titles or {}
    spans = periods(kind, today, attempts[0].day if attempts else None)
    current = spans[0] if spans else (today - timedelta(days=PERIOD_DAYS[kind] - 1), today)
    previous = spans[1] if spans else None
    now, before = _inside(current, attempts), _inside(previous, attempts)
    tries = split_first_tries(attempts)
    skills = _by_skill(tries, current if spans else None, previous)
    found = recalls(attempts)
    memory = _memory(_inside(current, found))
    memory["before_percent"] = _memory(_inside(previous, found))["percent"]
    memory["topics"] = [titles.get(t, t) for t in memory["topics"]]
    improving = {
        "without_hints": _unaided(now),
        "without_hints_before": _unaided(before),
        "by_difficulty": _by_difficulty(now, before),
        "memory": memory,
        "scores": [{"day": a.day.isoformat(), "type": a.task_type, "score": a.score}
                   for a in attempts if a.task_type in ("duel", "boss") and a.score is not None],
        "weak_to_strong": [titles.get(t, t) for t in weak_to_strong(attempts)],
    }
    return {
        "period": kind,
        "from": current[0].isoformat(),
        "to": current[1].isoformat(),
        "compared_with": [d.isoformat() for d in previous] if previous else None,
        "summary": _summary(skills, improving),
        "skills": skills,
        "improving": improving,
        "activity": _by_activity(attempts, current),
        "consistency": {"active_days": len({a.day for a in now}), "days": PERIOD_DAYS[kind],
                        "streak": streak, "minutes": sum(a.minutes for a in now),
                        "total_minutes": sum(a.minutes for a in attempts)},
        "checks": compare_checks(checks, attempts),
    }


def _shown(value, suffix: str = "") -> str:
    return NOT_ENOUGH if value is None else f"{value}{suffix}"


def check_lines(result: dict) -> list[str]:
    """The progress check comparison as Markdown lines."""
    lines = [result["verdict"]]
    lines += [f"- {r['skill']}: {r['first']:g} -> {r['latest']:g} ({r['mark']})"
              for r in result["skills"]]
    if result["checks"]:
        lines.append(f"- Checks taken: {result['count']}, latest took "
                     f"{result['checks'][-1]['minutes']} minutes")
    lines.append(f"- Hints per problem: {_shown(result['hints_per_problem'])}")
    lines.append(f"- Remembered after {MEMORY_DAYS}+ days: "
                 f"{_shown(result['memory']['percent'], '%')}")
    if result["suggestion"]:
        lines.append(result["suggestion"])
    return lines


def lines(result: dict) -> list[str]:
    """The report as Markdown lines."""
    against = result["compared_with"]
    span = f"{result['from']} to {result['to']}"
    span += f", compared with {against[0]} to {against[1]}" if against else (
        ". Comparing all history needs 60 days: not enough data yet")
    out = [f"# Progress report ({result['period']})", span, "", "## Summary", *result["summary"],
           "", "## By skill (first tries; repeats counted apart)"]
    for row in result["skills"]:
        now, before = row["now"], row["before"]
        out.append(
            f"- {row['skill']}: {row['mark']}. First tries {now['first_tries']} "
            f"({_shown(now['first_try_percent'], '%')}), before {before['first_tries']} "
            f"({_shown(before['first_try_percent'], '%')}). Repeats {now['repeats']} "
            f"({_shown(now['repeat_percent'], '%')})")
    if not result["skills"]:
        out.append(f"- {NOT_ENOUGH}")
    improving = result["improving"]
    out += ["", "## How you're improving",
            f"- Problems solved without hints: {_shown(improving['without_hints'])} "
            f"(before: {_shown(improving['without_hints_before'])})"]
    for row in improving["by_difficulty"]:
        out.append(
            f"- {row['difficulty'].title()} problems: hints {_shown(row['hints'])} (before "
            f"{_shown(row['hints_before'])}), minutes {_shown(row['minutes'])} (before "
            f"{_shown(row['minutes_before'])})")
    memory = improving["memory"]
    out.append(f"- Remembered after {MEMORY_DAYS}+ days: {_shown(memory['percent'], '%')} "
               f"(before: {_shown(memory['before_percent'], '%')})")
    if memory["topics"]:
        out.append(f"- Still remembered: {', '.join(memory['topics'])}")
    scores = improving["scores"][-10:]
    out.append("- Duel and boss scores: " + (", ".join(
        f"{s['day']} {s['type']} {s['score']:g}/5" for s in scores) or "none yet"))
    out.append(f"- Weak topics now strong: {', '.join(improving['weak_to_strong']) or 'none yet'}")
    out += ["", "## By activity"]
    for row in result["activity"]:
        linked = (NOT_ENOUGH if row["remembered_percent"] is None
                  else f"linked with remembering {row['remembered_percent']}% of later reviews")
        out.append(f"- {row['type']}: {row['minutes']} minutes over {row['attempts']}; {linked}")
    if not result["activity"]:
        out.append(f"- {NOT_ENOUGH}")
    c = result["consistency"]
    out += ["", "## Consistency",
            f"- Active days: {c['active_days']} of {c['days']}",
            f"- Streak: {c['streak']}",
            f"- Time: {c['minutes']} minutes in this period, {c['total_minutes']} in total",
            "", "## Progress checks", *check_lines(result["checks"])]
    return out

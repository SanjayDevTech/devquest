from datetime import date, timedelta

from conftest import Game

from devquest import checks, db, report
from devquest.report import Attempt, Check

TODAY = date(2031, 6, 30)


def at(days_ago: int, result: str = "pass", n: int = 0, **fields) -> Attempt:
    fields.setdefault("area", "Backend")
    fields.setdefault("topic", f"t{n}")
    return Attempt(TODAY - timedelta(days=days_ago), fields.pop("task_type", "concept"), result,
                   **fields)


def build(attempts, kind="week", checked=()):
    return report.build(kind, TODAY, sorted(attempts, key=lambda a: a.day), list(checked))


def test_periods_and_all_needs_sixty_days():
    assert report.periods("week", TODAY, None) == (
        (TODAY - timedelta(6), TODAY), (TODAY - timedelta(13), TODAY - timedelta(7)))
    assert report.periods("month", TODAY, None)[1][1] == TODAY - timedelta(30)
    assert report.periods("all", TODAY, TODAY - timedelta(58)) is None
    first = TODAY - timedelta(59)
    assert report.periods("all", TODAY, first)[1] == (first, first + timedelta(29))


def test_only_first_tries_decide_the_mark_and_five_are_needed():
    before = [at(10, "miss", n) for n in range(5)]
    now = [at(1, "pass", n) for n in range(10, 15)]
    repeats = [at(0, "miss", n) for n in range(10, 15)]
    row = build(before + now + repeats)["skills"][0]
    assert row["mark"] == "up"
    assert (row["now"]["first_try_percent"], row["now"]["repeat_percent"]) == (100, 0)
    short = build(before + now[:4])
    assert short["skills"][0]["mark"] == "not enough data yet"
    assert "not enough data" in short["summary"][0]


def test_hints_and_minutes_compare_only_the_same_difficulty():
    common = dict(task_type="leetcode", area="LeetCode")
    before = [at(10, n=n, difficulty="easy", hints=2, minutes=30, **common) for n in range(5)]
    now = [at(1, n=n, difficulty="easy", minutes=20, **common) for n in range(10, 15)]
    hard = [at(1, n=n, difficulty="hard", hints=4, **common) for n in range(20, 22)]
    improving = build(before + now + hard)["improving"]
    easy, harder = improving["by_difficulty"]
    assert (easy["hints"], easy["hints_before"], easy["minutes"]) == (0, 2, 20)
    assert harder["hints"] is None
    assert (improving["without_hints"], improving["without_hints_before"]) == (5, 0)


def test_memory_after_seven_days_and_weak_to_strong():
    history = [at(20, n=1), at(13, n=1), at(12, n=2), at(6, n=2)]
    assert [a.topic for a in report.recalls(sorted(history, key=lambda a: a.day))] == ["t1"]
    turned = [at(30 - i, result, 3) for i, result in
              enumerate(["miss", "miss", "partial", "pass", "pass", "pass"])]
    assert report.weak_to_strong(turned) == ["t3"]
    assert report.weak_to_strong(turned[:4]) == []


def test_no_one_and_several_checks():
    assert "No progress check yet" in report.compare_checks([])["verdict"]
    first = Check(TODAY - timedelta(37), {"Backend": 2, "HLD": 3})
    assert "Too little data" in report.compare_checks([first])["verdict"]
    better = report.compare_checks([first, Check(TODAY, {"Backend": 4, "HLD": 3})])
    assert (better["improved"], better["not_improved"]) == (["Backend"], ["HLD"])
    assert better["suggestion"] is None
    same = report.compare_checks([first, Check(TODAY, {"Backend": 2, "HLD": 3})])
    assert "No clear improvement" in same["verdict"] and same["suggestion"]


def test_check_schedule_and_scores_stay_apart_from_xp():
    game = Game()
    day = game.now.date()
    answer = {"skill": "Backend", "question": "What is a cache?", "answer": "A copy"}
    data = {"minutes": 15, "scores": {"Backend": 3}, "answers": [answer]}
    with db.session() as conn:
        assert checks.next_due(conn, day) == day
        checks.save(conn, data, day)
        assert checks.next_due(conn, day) == day + timedelta(7)
        assert checks.postpone(conn, day + timedelta(7), 3) == day + timedelta(10)
        assert checks.next_due(conn, day + timedelta(7)) == day + timedelta(10)
        checks.skip(conn, day + timedelta(10))
        assert checks.next_due(conn, day + timedelta(10)) == day + timedelta(40)
    assert game.progress().xp == 0

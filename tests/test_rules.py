from datetime import date, timedelta

from devquest import rules
from devquest.rules import Earned

DAY = date(2031, 3, 3)


def many(days: int, xp: int = 250) -> list[Earned]:
    return [Earned(DAY + timedelta(days=i), "concept", "pass", xp) for i in range(days)]


def boss(offset: int, result: str = "pass") -> Earned:
    return Earned(DAY + timedelta(days=offset), "boss", result, 150)


def test_level_thresholds_medals_and_the_cap():
    assert [rules.total_xp_for_level(n) for n in (2, 10, 20, 35, 50)] == [
        30, 2430, 10830, 34680, 72030]
    assert (rules.level_for_xp(29), rules.level_for_xp(30)) == (1, 2)
    assert rules.level_for_xp(10**7) == 50
    assert [rules.medal(n) for n in (9, 10, 20, 35, 50)] == [
        "Bronze", "Silver", "Gold", "Platinum", "Diamond"]


def test_daily_limits():
    items = [Earned(DAY, "concept", "pass", 50)] * 6 + [boss(0)]
    assert rules.progress(items).xp == 250 + 150
    learned = [Earned(DAY, "learned", "pass", 15)] * 3
    assert rules.progress(learned).xp == 15


def test_a_medal_gate_holds_until_a_boss_is_passed_and_keeps_the_xp():
    waiting = rules.progress(many(12))  # 3000 XP is level 11 without the gate
    assert (waiting.level, waiting.waiting_gate, waiting.xp) == (9, 10, 3000)
    assert rules.progress(many(12) + [boss(20, "partial")]).level == 9
    passed = rules.progress(many(12) + [boss(20)])
    assert (passed.level, passed.waiting_gate) == (11, None)


def test_a_boss_passed_too_early_does_not_open_the_gate():
    assert rules.progress([boss(0)] + many(12)).level == 9

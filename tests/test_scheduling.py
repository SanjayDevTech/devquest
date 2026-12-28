from datetime import date, timedelta

from devquest.scheduling import review_state, streak

MONDAY = date(2031, 3, 3)


def day(offset: int) -> date:
    return MONDAY + timedelta(days=offset)


def test_passes_climb_the_intervals_and_stay_on_the_last():
    events = []
    for offset, expected in ((0, 1), (1, 3), (4, 7), (11, 14), (25, 14)):
        events.append((day(offset), "pass"))
        assert review_state(events).due == day(offset + expected)


def test_miss_restarts():
    state = review_state([(day(0), "pass"), (day(1), "pass"), (day(4), "miss")])
    assert state.due == day(5)


def test_partial_repeats_the_same_interval():
    state = review_state([(day(0), "pass"), (day(1), "pass"), (day(4), "partial")])
    assert state.due == day(7)
    assert review_state([(day(0), "partial")]).due == day(1)


def test_no_history():
    assert review_state([]) is None
    assert streak([], MONDAY) == 0


def test_one_missed_day_is_forgiven_but_not_counted():
    assert streak([day(0), day(2)], day(2)) == 2


def test_two_missed_days_in_a_week_break_the_streak():
    assert streak([day(0), day(3)], day(3)) == 1


def test_the_second_miss_in_a_week_resets_even_when_apart():
    assert streak([day(0), day(2), day(4)], day(4)) == 1


def test_missed_sunday_then_monday_are_both_forgiven():
    assert streak([day(5), day(8)], day(8)) == 2


def test_week_crossing_new_year():
    # 29 December 2031 to 4 January 2032 is one ISO week.
    start = date(2031, 12, 29)
    active = [start + timedelta(days=i) for i in (0, 1, 2, 4, 5)]
    assert streak(active, start + timedelta(days=5)) == 5


def test_today_does_not_break_the_streak():
    assert streak([day(0), day(1)], day(2)) == 2
    assert streak([day(0), day(1)], day(3)) == 2  # yesterday forgiven, today still open
    assert streak([day(0), day(1)], day(4)) == 0

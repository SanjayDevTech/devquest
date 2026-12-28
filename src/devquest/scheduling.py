"""Review dates and streaks.

Pure functions only: no database, terminal or system clock. Callers pass in
today's date, the review intervals and the activity dates.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

DEFAULT_INTERVALS: tuple[int, ...] = (1, 3, 7, 14)


@dataclass(frozen=True)
class Review:
    """Where one item is on the review ladder."""

    step: int
    due: date
    last: date


def review_state(
    events: Iterable[tuple[date, str]], intervals: Sequence[int] = DEFAULT_INTERVALS
) -> Review | None:
    """Replay `(day, result)` events, oldest first, and return the next review.

    A pass moves to the next interval and stays on the last one. A miss restarts
    at the first interval. A partial repeats the current interval.
    """
    step = -1
    last: date | None = None
    for day, result in events:
        if result == "pass":
            step = min(step + 1, len(intervals) - 1)
        elif result == "miss":
            step = 0
        else:
            step = min(max(step, 0), len(intervals) - 1)
        last = day
    if last is None:
        return None
    return Review(step, last + timedelta(days=intervals[step]), last)


def is_due(
    events: Iterable[tuple[date, str]],
    today: date,
    intervals: Sequence[int] = DEFAULT_INTERVALS,
) -> bool:
    """True when the item has history and its review date has arrived."""
    state = review_state(events, intervals)
    return state is not None and state.due <= today


def streak(activity: Iterable[date], today: date) -> int:
    """Current streak in active days.

    One missed day per ISO week is forgiven: it keeps the streak without adding
    to it. Today never breaks the streak, because the day isn't over.
    """
    active = {day for day in activity if day <= today}
    if not active:
        return 0
    count = 0
    forgiven: set[tuple[int, int]] = set()
    day = min(active)
    while day <= today:
        if day in active:
            count += 1
        elif day != today and count:
            week = day.isocalendar()[:2]
            if week in forgiven:
                count = 0
            else:
                forgiven.add(week)
        day += timedelta(days=1)
    return count

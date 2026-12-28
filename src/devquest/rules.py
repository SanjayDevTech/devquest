"""XP, levels, medals and medal gates. Every level rule lives in this file.

Pure functions only. An attempt's `base_xp` is fixed when it is saved, so a
later plan change or an import can never take XP away.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

MAX_LEVEL = 50
DAILY_CAP = 250
BOSS_PASSED_XP = 150
BOSS_DONE_XP = 100
TASK_XP_MIN, TASK_XP_MAX = 5, 50

DEFAULT_XP: dict[str, tuple[int, int]] = {
    # task type: (without hints, with hints)
    "leetcode": (30, 15),
    "concept": (20, 20),
    "build": (40, 40),
    "duel": (40, 40),
    "review": (10, 10),
    "learned": (15, 15),
}
BUILTIN_TYPES = ("duel", "boss", "review", "learned")
CODE_PROOFS = ("code", "commit", "test", "file")
PROOF_TYPES = (*CODE_PROOFS, "summary")

MEDALS: tuple[tuple[int, str], ...] = (
    (50, "Diamond"),
    (35, "Platinum"),
    (20, "Gold"),
    (10, "Silver"),
    (1, "Bronze"),
)
GATES = (10, 20, 35, 50)


def total_xp_for_level(level: int) -> int:
    return 30 * (level - 1) ** 2


def level_for_xp(xp: int) -> int:
    level = 1
    while level < MAX_LEVEL and xp >= total_xp_for_level(level + 1):
        level += 1
    return level


def medal(level: int) -> str:
    return next(name for start, name in MEDALS if level >= start)


def attempt_xp(
    task_type: str,
    result: str,
    hints: int,
    *,
    proof_kind: str,
    xp: int,
    xp_hints: int,
    has_summary: bool,
    has_proof: bool,
    review_due: bool,
) -> int:
    """XP one attempt is worth, before the daily limits.

    Code tasks earn only on a pass with proof. Summary tasks earn whenever a
    summary is saved, even on a partial or a miss.
    """
    if task_type == "boss":
        if not has_summary:
            return 0
        return BOSS_PASSED_XP if result == "pass" else BOSS_DONE_XP
    if proof_kind in CODE_PROOFS:
        if result != "pass" or not has_proof:
            return 0
    elif not has_summary:
        return 0
    if task_type == "review" and not review_due:
        return 0
    return xp_hints if hints > 0 else xp


@dataclass(frozen=True)
class Earned:
    """The parts of an attempt that decide totals."""

    day: date
    task_type: str
    result: str
    base_xp: int


@dataclass(frozen=True)
class Progress:
    xp: int
    level: int
    xp_by_day: dict[date, int]
    waiting_gate: int | None  # level held back until a boss is passed

    @property
    def medal(self) -> str:
        return medal(self.level)

    @property
    def next_level_xp(self) -> int | None:
        """Total XP needed for the next level, or None at the top."""
        return None if self.level >= MAX_LEVEL else total_xp_for_level(self.level + 1)


def day_total(items: list[Earned]) -> int:
    """XP counted for one day: bosses in full, one learned entry, the rest capped."""
    boss = sum(i.base_xp for i in items if i.task_type == "boss")
    learned = max((i.base_xp for i in items if i.task_type == "learned"), default=0)
    rest = sum(i.base_xp for i in items if i.task_type not in ("boss", "learned"))
    return boss + min(rest + learned, DAILY_CAP)


def _gated_level(xp: int, cleared: int) -> int:
    level = level_for_xp(xp)
    if cleared < len(GATES):
        level = min(level, GATES[cleared] - 1)
    return level


def progress(attempts: Iterable[Earned]) -> Progress:
    """Replay attempts, oldest first, into XP, level and any waiting gate.

    A gate opens for a boss passed after the level just before it was reached.
    """
    days: dict[date, list[Earned]] = {}
    totals: dict[date, int] = {}
    xp = 0
    cleared = 0
    for item in attempts:
        level_before = _gated_level(xp, cleared)
        bucket = days.setdefault(item.day, [])
        bucket.append(item)
        new_total = day_total(bucket)
        xp += new_total - totals.get(item.day, 0)
        totals[item.day] = new_total
        if (
            item.task_type == "boss"
            and item.result == "pass"
            and cleared < len(GATES)
            and level_before >= GATES[cleared] - 1
        ):
            cleared += 1
    level = _gated_level(xp, cleared)
    waiting = None
    if cleared < len(GATES) and level_for_xp(xp) >= GATES[cleared]:
        waiting = GATES[cleared]
    return Progress(xp, level, totals, waiting)

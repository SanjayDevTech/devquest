from datetime import datetime, timedelta

import pytest

from devquest import attempts, db, plan, study, today

PLAN = """
name = "Test plan"

[goal]
text = "Learn things"

[[tasks]]
id = "leetcode"
title = "Problem"
areas = ["LeetCode"]

[[tasks]]
id = "concept"
title = "Concept"
areas = ["Backend"]

[[topics]]
id = "arrays"
title = "Arrays"
area = "LeetCode"
[[topics.problems]]
title = "Two Sum"
difficulty = "easy"
url = "https://example.com/two-sum"

[[topics]]
id = "caching"
title = "Caching"
area = "Backend"

[[topics]]
id = "queues"
title = "Queues"
area = "Backend"
"""

START = datetime(2031, 3, 3, 9, 0).astimezone()  # a made-up Monday


class Game:
    """A fresh database with a plan, driven by a fake clock."""

    def __init__(self, text: str = PLAN, start: datetime = START):
        self.now = start
        with db.session(create=True) as conn:
            self._apply(conn, text, use_today=True)

    def _apply(self, conn, text, use_today):
        change = plan.prepare(conn, text, self.now.date())
        return plan.apply(conn, change, self.now.date(), self.now, use_today)

    def apply(self, text: str, use_today: bool = False):
        with db.session() as conn:
            return self._apply(conn, text, use_today)

    def next_day(self, days: int = 1):
        self.now += timedelta(days=days)

    def log(self, task_type: str, result: str = "pass", **fields):
        self.now += timedelta(seconds=1)
        with db.session() as conn:
            active, sha = plan.load_active(conn, self.now.date())
            today.ensure(conn, active, sha, self.now.date())
            entry = attempts.Entry(task_type, result, **fields)
            return attempts.record(conn, active, sha, entry, self.now)

    def quests(self):
        with db.session() as conn:
            active, sha = plan.load_active(conn, self.now.date())
            return today.ensure(conn, active, sha, self.now.date())

    def progress(self):
        with db.session() as conn:
            return attempts.progress(conn)

    def due(self):
        with db.session() as conn:
            active, _ = plan.load_active(conn, self.now.date())
            return attempts.due(conn, active, self.now.date())


@pytest.fixture(autouse=True)
def data_home(tmp_path, monkeypatch):
    monkeypatch.setenv("DEVQUEST_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(study, "find_links", lambda *args, **kwargs: [])  # no web searches
    return tmp_path / "home"


@pytest.fixture
def game():
    return Game()

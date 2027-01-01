import shutil
import subprocess
import sys
import tomllib
from datetime import timedelta
from pathlib import Path

import pytest
from conftest import PLAN, Game

from devquest import DevQuestError, attempts, checks, db, notes, paths, plan, transfer


def test_a_day_of_quests(game, tmp_path):
    first = game.quests()
    assert [q["type"] for q in first] == ["leetcode", "concept"]
    assert first[0]["item"] == "two-sum"
    solution = tmp_path / "two_sum.py"
    solution.write_text("def two_sum(): ...\n")
    assert game.log("leetcode", topic="arrays", item="two-sum", file=str(solution)).xp == 30
    assert game.log("concept", "miss", topic=first[1]["topic"], notes="Mixed up two ideas").xp == 20
    assert [q["done"] for q in game.quests()] == [True, True]
    assert [q["topic"] for q in game.quests()] == [q["topic"] for q in first]


def test_invalid_and_reused_proof_is_rejected(game, tmp_path):
    with pytest.raises(DevQuestError, match="needs one proof"):
        game.log("leetcode", topic="arrays")
    with pytest.raises(DevQuestError, match="not found"):
        game.log("leetcode", topic="arrays", file=str(tmp_path / "missing.py"))
    with pytest.raises(DevQuestError, match="failed"):
        game.log("leetcode", topic="arrays", test=f'"{sys.executable}" -c "raise SystemExit(1)"')
    with pytest.raises(DevQuestError, match="needs a summary"):
        game.log("concept", topic="caching")
    command = f'"{sys.executable}" -c "pass"'
    assert game.log("leetcode", topic="arrays", test=command, test_dir=str(tmp_path)).xp == 30
    game.next_day()
    with pytest.raises(DevQuestError, match="already used"):
        game.log("leetcode", topic="arrays", test=command, test_dir=str(tmp_path))
    assert game.progress().xp == 30


@pytest.mark.skipif(not shutil.which("git"), reason="git is not installed")
def test_a_commit_proves_work_once(game, tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_COMMITTER_DATE", game.now.isoformat())
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args):
        return subprocess.run(
            ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
            check=True, capture_output=True, text=True).stdout.strip()

    git("init", "-q")
    git("commit", "-q", "--allow-empty", "-m", "empty")
    with pytest.raises(DevQuestError, match="changes no files"):
        game.log("build", commit_hash=git("rev-parse", "HEAD"), repo=str(repo))
    (repo / "work.py").write_text("x = 1\n")
    git("add", "work.py")
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2020-01-01T12:00:00")
    git("commit", "-q", "-m", "old work")
    with pytest.raises(DevQuestError, match="before the task"):
        game.log("build", commit_hash=git("rev-parse", "HEAD"), repo=str(repo))
    monkeypatch.setenv("GIT_COMMITTER_DATE", game.now.isoformat())
    git("commit", "-q", "--amend", "--no-edit", "--reset-author")
    head = git("rev-parse", "HEAD")
    with pytest.raises(DevQuestError, match="doesn't exist"):
        game.log("build", commit_hash="1234567", repo=str(repo))
    assert game.log("build", commit_hash=head, repo=str(repo)).xp == 40
    with pytest.raises(DevQuestError, match="already used"):
        game.log("build", commit_hash=head[:8], repo=str(repo))


def test_reviews_earn_only_when_due(game):
    game.log("concept", topic="caching", notes="Explained write-through")
    assert game.log("review", topic="caching", notes="Early").xp == 0
    game.next_day(10)
    assert [d["topic"] for d in game.due()] == ["caching"]
    assert game.log("review", topic="caching", notes="Recalled it").xp == 10


def test_a_boss_gives_xp_once_and_its_gaps_become_reviews(game):
    fields = dict(covered=["arrays", "caching"], gaps=["queues"], score=2, notes="Weak on queues")
    assert game.log("boss", "partial", **fields).xp == 100
    with pytest.raises(DevQuestError, match="already used"):
        game.log("boss", "partial", **fields)
    game.next_day()
    assert [d["topic"] for d in game.due()] == ["queues"]


def test_boss_xp_counts_once_a_day_also_after_an_import(game, tmp_path, monkeypatch):
    def fight(result, notes):
        return game.log("boss", result, covered=["arrays", "caching"], score=2, notes=notes).xp

    assert [fight("miss", "a"), fight("miss", "b"), fight("pass", "c")] == [100, 0, 50]
    with db.session() as conn:
        data = transfer.export_data(conn, game.now)
    monkeypatch.setenv("DEVQUEST_HOME", str(tmp_path / "other"))
    with db.session(create=True) as conn:
        transfer.import_data(conn, data, game.now.date())
        assert attempts.progress(conn).xp == 150


def test_a_failed_verdict_can_be_tried_again(data_home, monkeypatch):
    from devquest import app

    replies = [{"structured_output": {"scores": {}}}, {"structured_output": {"scores": {"A": 3}}}]

    class Fake:
        def __init__(self, *args, **kwargs):
            pass

        def ask(self, message, schema=None):
            return replies.pop(0)

    monkeypatch.setattr(app, "Tutor", Fake)
    monkeypatch.setattr(app, "confirm", lambda question: True)
    shape = app.schema(scores=app.schema(A={"type": "number"}))
    assert app.Chat("job", "check", False).data("score", shape) == {"scores": {"A": 3}}


def test_names_stay_apart_and_skills_match_whatever_the_case(game):
    for name in ("", "Кэш"):
        with pytest.raises(DevQuestError, match="letters"):
            plan.topic_slug(name)
    for skill, day in (("Backend", 0), ("backend", 1)):
        saved = {"minutes": 5, "scores": {skill: 3},
                 "answers": [{"skill": skill, "question": f"q{day}", "answer": "a"}]}
        with db.session() as conn:
            checks.save(conn, saved, game.now.date() + timedelta(days=day))
    with db.session() as conn:
        assert [list(c.scores) for c in checks.done_checks(conn)] == [["Backend"], ["Backend"]]


def test_a_boss_gap_with_no_topic_is_added_and_reviewed(game, monkeypatch):
    from devquest import app

    monkeypatch.setattr(app, "_now", lambda: game.now)
    gaps = app._boss_gaps({"gaps": ["queues"], "new_gaps": [{"title": "Back pressure",
                                                             "area": "Backend"}]})
    assert gaps == ["back-pressure", "queues"]
    game.log("boss", "partial", covered=["arrays", "caching"], gaps=gaps, score=2, notes="n")
    game.next_day()
    assert sorted(d["topic"] for d in game.due()) == ["back-pressure", "queues"]


def test_a_changed_plan_keeps_history_and_starts_tomorrow(game):
    game.log("concept", topic="queues", notes="At least once delivery")
    without_queues = PLAN.split('[[topics]]\nid = "queues"')[0].replace("Test plan", "Smaller")
    start = game.apply(without_queues)
    assert start == game.now.date().fromordinal(game.now.date().toordinal() + 1)
    with db.session() as conn:
        assert plan.load_active(conn, game.now.date())[0].name == "Test plan"
    game.next_day()
    game.quests()
    with db.session() as conn:
        assert "queues" not in [t["id"] for t in attempts.topics(conn)]
    assert game.progress().xp == 20
    game.apply(PLAN, use_today=True)
    with db.session() as conn:
        assert "queues" in [t["id"] for t in attempts.topics(conn)]
    assert list(paths.backups().glob("plan-*.toml"))


def test_a_broken_plan_is_rejected_and_the_old_one_stays(game):
    for broken, problem in (
        ("name = ", "isn't valid TOML"),
        (PLAN.replace('title = "Problem"', 'title = "Problem"\nxp = 900'), "from 5 to 50"),
        (PLAN.replace('id = "queues"', 'id = "caching"'), "used twice"),
        ("boss_xp = 999\n" + PLAN, "unknown setting"),
    ):
        with pytest.raises(plan.PlanError, match=problem):
            game.apply(broken, use_today=True)
    assert paths.plan_file().read_text(encoding="utf-8") == PLAN


def test_a_one_day_phase_and_a_weekly_task(game):
    day = game.now.date()
    weekly = PLAN + f"""
[[tasks]]
id = "essay"
title = "Essay"
proof = "summary"
xp = 25
schedule = "weekly"

[[phases]]
name = "Interview eve"
start = {day}
end = {day}
tasks = ["concept", "concept"]
"""
    game.apply(weekly, use_today=True)
    assert [q["type"] for q in game.quests()] == ["concept", "concept"]
    game.next_day()
    assert [q["type"] for q in game.quests()] == ["leetcode", "concept", "essay"]
    game.log("essay", notes="Wrote it")
    game.next_day()
    assert "essay" not in [q["type"] for q in game.quests()]
    game.next_day(6)
    assert "essay" in [q["type"] for q in game.quests()]


def test_moving_the_goal_date_moves_later_phases(game):
    text = PLAN.replace('text = "Learn things"', 'text = "Learn things"\ndate = 2031-06-01') + """
[[phases]]
name = "Final week"
start = 2031-05-25
end = 2031-05-31
"""
    game.apply(text, use_today=True)
    with db.session() as conn:
        change = plan.prepare(conn, text.replace("date = 2031-06-01", "date = 2031-06-15"),
                              game.now.date())
    assert change.plan.phases[0].start.isoformat() == "2031-06-08"
    assert any("Final week" in line for line in change.lines)


def test_goal_dates_of_every_kind_and_both_templates():
    from importlib import resources

    for goal in ("", 'date = 2040-01-01\ndate_status = "tentative"',
                 'date = 2040-01-01\ndate_status = "fixed"',
                 'date = 2000-01-01\ndate_status = "fixed"'):
        parsed = plan.parse(PLAN.replace('text = "Learn things"', goal))
        assert (parsed.goal_date is None) == (not goal)
    templates = resources.files("devquest") / "data" / "templates"
    for name in ("interview-prep", "blank"):
        parsed = plan.parse((templates / f"{name}.toml").read_text(encoding="utf-8"))
        assert parsed.goal_date is None and parsed.tasks


def test_export_then_import_twice_gives_the_same_totals(game, tmp_path, monkeypatch):
    solution = tmp_path / "s.py"
    solution.write_text("print(1)\n")
    game.log("leetcode", topic="arrays", item="two-sum", file=str(solution), hints=1)
    game.log("concept", topic="caching", notes="ok")
    game.next_day(2)
    game.log("review", topic="caching", notes="still ok")
    with db.session() as conn:
        data = transfer.export_data(conn, game.now)
    original = game.progress()
    data["attempts"][0]["base_xp"] = 99999  # made-up XP is ignored

    monkeypatch.setenv("DEVQUEST_HOME", str(tmp_path / "second"))
    for expected in (3, 0):
        with db.session(create=True) as conn:
            assert transfer.import_data(conn, data, game.now.date()) == expected
    other = game.progress()
    assert (other.xp, other.level) == (original.xp, original.level) == (45, 2)


def test_two_data_folders_do_not_affect_each_other(game, tmp_path, monkeypatch):
    game.log("concept", topic="caching", notes="first folder")
    monkeypatch.setenv("DEVQUEST_HOME", str(tmp_path / "friend"))
    friend = Game('name = "Spanish"\n[[tasks]]\nid = "speak"\ntitle = "Speak"\n'
                  'proof = "summary"\nxp = 20\n')
    assert friend.progress().xp == 0
    assert friend.log("speak", notes="Ordered food").xp == 20


def test_messages_do_not_repeat_within_ten_picks(game):
    from devquest import messages

    with db.session() as conn:
        picked = [messages.pick(conn, "greeting") for _ in range(60)]
    assert all(len(set(picked[i:i + 11])) == 11 for i in range(len(picked) - 10))


def test_chat_results_import_ignores_fake_xp_and_proof_comes_later(game, tmp_path):
    day = game.now.date().isoformat()
    data = {"format": "devquest-results", "version": 1, "attempts": [
        {"date": day, "type": "duel", "topic": "caching", "result": "partial", "score": 3,
         "notes": "Missed eviction", "xp": 9999},
        {"date": day, "type": "leetcode", "topic": "arrays", "item": "two-sum",
         "result": "pass", "base_xp": 9999},
    ]}
    for expected in (2, 0):
        with db.session() as conn:
            found = transfer.import_results(conn, data, game.now)
        assert found.added == expected
        if expected:
            waiting = found.need_proof[0][0]
    assert game.progress().xp == 40

    solution = tmp_path / "solution.py"
    solution.write_text("answer = 1\n")
    with db.session() as conn:
        active = plan.load_active(conn, game.now.date())[0]
        saved = attempts.prove(conn, lambda sha: active, waiting[:8], game.now.date(),
                               commit_hash=None, repo=None, test=None, test_dir=None,
                               file=str(solution))
    assert saved.xp == 30 and game.progress().xp == 70


def test_a_chat_check_imports_once_and_stays_apart_from_xp(game):
    check = {"date": game.now.date().isoformat(), "minutes": 20, "scores": {"Backend": 3},
             "answers": [{"skill": "Backend", "question": "What is a queue?", "answer": "FIFO"}]}
    data = {"format": "devquest-results", "version": 1, "checks": [check]}
    for _ in range(2):
        with db.session() as conn:
            transfer.import_results(conn, data, game.now)
    with db.session() as conn:
        assert conn.execute("SELECT COUNT(*) FROM checks").fetchone()[0] == 1
    assert game.progress().xp == 0


def test_share_cards_have_correct_totals_and_nothing_private(game, tmp_path):
    from PIL import Image

    from devquest import share

    with db.session() as conn:
        assert share.gather(conn, "month", game.now.date()) is None
    game.log("concept", topic="caching", notes="secret note")
    game.next_day(3)
    game.log("concept", topic="queues", notes="another secret")
    game.next_day(10)
    game.log("duel", topic="caching", notes="third secret", score=4)
    with db.session() as conn:
        cards = {p: share.gather(conn, p, game.now.date()) for p in share.PERIODS}
    assert [(c.xp, c.tasks) for c in cards.values()] == [(40, 1), (40, 1), (80, 3)]
    text = share.caption(cards["month"]).lower()
    for private in ("secret", "caching", "queues", "learn things", "test plan"):
        assert private not in text and private not in str(cards["month"]).lower()
    files = share.save_all(cards["month"])  # one card: drawing is slow
    assert [Image.open(f).size for f in files] == list(share.SHAPES.values())


def test_a_connected_leetcode_account_decides_a_pass(game, monkeypatch):
    from devquest import leetcode

    accepted = []
    monkeypatch.setattr(leetcode, "fetch", lambda name: accepted)
    with db.session() as conn:
        leetcode.connect(conn, "someone")
    two_sum = PLAN.replace("https://example.com/two-sum", "https://leetcode.com/problems/two-sum/")
    game.apply(two_sum, use_today=True)
    fields = dict(topic="arrays", item="two-sum")

    accepted.append({"id": "1", "titleSlug": "two-sum",
                     "timestamp": str(int(game.now.timestamp()) - 86400 * 3)})
    with pytest.raises(DevQuestError, match="no accepted"):
        game.log("leetcode", **fields)
    accepted.insert(0, {"id": "2", "titleSlug": "two-sum",
                        "timestamp": str(int(game.now.timestamp()))})
    assert game.log("leetcode", **fields).xp == 30
    with pytest.raises(DevQuestError, match="already used"):
        game.log("leetcode", **fields)


def test_a_saved_cookie_checks_your_own_submissions(game, monkeypatch):
    from devquest import leetcode

    today = game.now.date()
    answer = {"data": {"userStatus": {"isSignedIn": True, "username": "Me"}, "submissionList": {
        "submissions": [{"id": "7", "statusDisplay": "Accepted",
                         "timestamp": str(int(game.now.timestamp()))}]}}}
    monkeypatch.setattr(leetcode, "_post", lambda body, cookie="": answer)
    monkeypatch.setattr(leetcode, "fetch", lambda name: [])  # the public list is empty
    with pytest.raises(DevQuestError, match="leetcode session"):
        leetcode.verify("me", "two-sum", today)
    leetcode.save_session("x" * 30)
    assert leetcode.verify("me", "two-sum", today).fingerprint == "leetcode:7"
    with pytest.raises(DevQuestError, match="no accepted"):
        leetcode.verify("someone-else", "two-sum", today)  # not the cookie's account


def test_the_accepted_submission_is_read_after_the_check(data_home, monkeypatch):
    from devquest import app, leetcode
    from devquest.proof import Proof

    monkeypatch.setattr(leetcode, "session", lambda: "cookie")
    monkeypatch.setattr(app.arena, "has_leetcode_mcp", lambda: True)
    monkeypatch.setattr(app.home, "choose", lambda question, options: options[0])
    monkeypatch.setattr(leetcode, "verify", lambda *args: Proof("leetcode", "leetcode:77", ""))
    monkeypatch.setattr(app.arena, "submitted_code", lambda number, cookie: f"# {number}")
    assert app._submitted_work("me", "two-sum", None) == "# 77"


def test_the_leetcode_cookie_is_never_exported(game):
    import json

    from devquest import arena, leetcode

    secret = "eyJ0eXAiOiJKV1Qi.not-a-real-cookie_123"
    leetcode.save_session(leetcode.clean_session(f"LEETCODE_SESSION={secret};"))
    assert leetcode.session() == secret
    arena.add_leetcode_mcp()
    arena.ensure()
    with db.session() as conn:
        assert secret not in json.dumps(transfer.export_data(conn, game.now))
    assert all(secret not in f.read_text(encoding="utf-8")
               for f in paths.arena().rglob("*") if f.is_file())


def test_the_app_has_the_same_plan_format_as_the_skills():
    root = Path(__file__).resolve().parents[1]
    packaged = root / "src" / "devquest" / "data" / "plan_format.md"
    assert packaged.read_text(encoding="utf-8") == (root / "skills" / "plan_format.md").read_text(
        encoding="utf-8")


def test_npx_ships_every_data_file():
    import json

    root = Path(__file__).resolve().parents[1]
    shipped = json.loads((root / "package.json").read_text(encoding="utf-8"))["files"]
    data = (root / "src" / "devquest" / "data").rglob("*")
    missing = [f.name for f in data if f.is_file() and f"src/**/*{f.suffix}" not in shipped]
    assert not missing


def test_update_notice_looks_online_once_a_day(game, monkeypatch):
    from datetime import date

    from devquest import update

    asked = []
    monkeypatch.delenv("DEVQUEST_NO_UPDATE_CHECK", raising=False)
    monkeypatch.setattr(update, "current", lambda: "0.2.0")
    monkeypatch.setattr(update, "fetch", lambda: asked.append(1) or "0.10.0")
    with db.session() as conn:
        assert update.available(conn, date(2026, 1, 1)) == "0.10.0"
        assert update.available(conn, date(2026, 1, 1)) == "0.10.0" and len(asked) == 1
        monkeypatch.setattr(update, "current", lambda: "0.10.0")
        assert update.available(conn, date(2026, 1, 2)) == ""
        db.set_meta(conn, "update_check", "off")
        assert update.available(conn, date(2026, 1, 3)) == "" and len(asked) == 2


def test_connected_apps_are_read_only():
    from devquest.connected import reads_only

    assert reads_only("mcp__claude_ai_Notion__notion-search")
    assert reads_only("mcp__claude_ai_Notion__notion-fetch")
    assert reads_only("mcp__drive__get_file")
    for tool in ("mcp__claude_ai_Notion__notion-update-page", "mcp__x__send_message",
                 "mcp__x__delete_draft", "Bash", "Write"):
        assert not reads_only(tool)


def test_game_screens_keep_unknown_commands_from_claude(monkeypatch):
    from devquest import app

    typed = iter(["/clear", "/compact now", "/home/me/sum.py", "/attach notes.txt", "/exit"])
    monkeypatch.setattr(app, "prompt", lambda *args, **kwargs: next(typed))
    assert app.read() == "/home/me/sum.py"
    assert app.read() == "/attach notes.txt"
    with pytest.raises(app.Leave):
        app.read()


def test_the_question_is_separated_from_the_explanation():
    from devquest import ui

    assert ui.split_ask("A cache is a copy.\n\nASK: When is it stale?") == (
        "A cache is a copy.", "When is it stale?")
    assert ui.split_ask("A cache is a copy.\n\nWhen is it stale?")[1] == "When is it stale?"
    assert len(ui.paragraphs("This is a sentence about caching. " * 12)) == 6
    ui.reply("Hello.\n\nASK: What have you built?\nHINT: exercises count")
    assert ui.take_hint() == "exercises count"
    assert ui.take_hint() == ""


def test_tab_types_the_grey_hint(monkeypatch):
    from prompt_toolkit import PromptSession
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.output import DummyOutput

    from devquest import app, ui

    with create_pipe_input() as keyboard:
        session = PromptSession(input=keyboard, output=DummyOutput())
        monkeypatch.setattr(app, "prompt", session.prompt)
        offer = "ASK: What have you built?\nHINT: Only exercises | A script | A web app"
        for keys, typed in (("\t, in Python", "Only exercises, in Python"),
                            ("\x1b[B\t", "A script"), ("\x1b[A\t", "A web app")):
            ui.reply(offer)
            keyboard.send_text(keys + "\r")
            assert app.read() == typed


def test_chat_leaves_opus_after_ordinary_messages():
    from devquest import engine

    model, calm = engine.next_model("sonnet", "opus", 0)
    used = []
    for wanted in ("sonnet", "haiku", "opus", "sonnet", "sonnet", "sonnet"):
        model, calm = engine.next_model(model, wanted, calm)
        used.append(model)
    assert used == ["opus"] * 5 + ["sonnet"]


def test_planning_talks_on_sonnet_and_writes_on_opus(monkeypatch):
    from devquest import app, engine

    monkeypatch.delenv("DEVQUEST_MODEL", raising=False)
    monkeypatch.setattr(engine.Meter, "weekly", lambda self: 0.1)
    replies = iter([{"say": "How long a day?", "ready": False}, {"say": "Got it.", "ready": True},
                    {"say": "I need one more thing.", "plan": ""},
                    {"say": "Anything else?", "ready": False}])
    asked = []

    class Fake:
        def __init__(self, job, fun, task):
            self.use(task)

        def use(self, task):
            self.model = engine.for_task(task)

        def data(self, message, shape, waiting=""):
            asked.append(self.model)
            return next(replies)

    typed = iter(["an hour", "a bit more"])

    def answer(*args):
        try:
            return next(typed)
        except StopIteration:
            raise app.Leave from None

    monkeypatch.setattr(app, "Chat", Fake)
    monkeypatch.setattr(app, "read", answer)
    with pytest.raises(app.Leave):
        app._plan_chat("Make a plan.", "Ask me.", False)
    assert asked == ["sonnet", "sonnet", "opus", "sonnet"]


def test_quests_can_be_done_in_any_order(monkeypatch):
    from devquest import app

    found = [{"title": name, "proof": "none", "done": False, "xp": 10} for name in ("A", "B")]
    offered = []

    def choose(question, options):
        offered.append(len(options) - 1)
        return options[-2]  # the last quest still open

    monkeypatch.setattr(app.home, "choose", choose)
    monkeypatch.setattr(app.ui, "quest_line", lambda number, quest: f"{number} {quest['title']}")
    assert app.pick_quest(found, False)["title"] == "B"
    found[1]["done"] = True
    assert app.pick_quest(found, False)["title"] == "A"  # one left: straight in
    assert app.pick_quest(found, True)["title"] == "A"
    assert offered == [2, 1]


def test_the_leaderboard_offer_comes_back_until_told_not_to(monkeypatch):
    from datetime import datetime

    from devquest import app

    with db.session(create=True):
        pass
    asked, answers = [], ["Skip for now", app.NEVER]
    monkeypatch.setattr(app.home, "choose", lambda *_: asked.append(1) or answers.pop(0))
    monkeypatch.setattr(app.attempts, "progress", lambda conn: type("P", (), {"xp": 20}))
    monkeypatch.setattr(app.board, "token", lambda: "")
    for day, expected in [(1, 1), (2, 1), (8, 2), (20, 2)]:
        monkeypatch.setattr(app, "_now", lambda day=day: datetime(2031, 3, day))
        app.offer_leaderboards()
        assert len(asked) == expected


def test_an_answer_may_start_with_a_slash(monkeypatch):
    from devquest import app

    typed = iter(["/hnt", "/todos GET, /todo/:id DELETE", "/todos"])
    monkeypatch.setattr(app, "prompt", lambda *a, **k: next(typed))
    assert app.read("you") == "/todos GET, /todo/:id DELETE"  # the typo was stopped
    assert app.read("you") == "/todos"


def test_sharing_opens_a_filled_in_post_and_copies_the_picture(monkeypatch, tmp_path):
    from datetime import date

    from devquest import app, share

    card = share.Card("day", date(2031, 3, 5), date(2031, 3, 5), 3, 40, 2, "Bronze", 2)
    opened, copied = [], []
    monkeypatch.setattr(app.home, "choose", lambda question, options: "X")
    monkeypatch.setattr(app.cli_board, "open_page", lambda address: opened.append(address) or True)
    monkeypatch.setattr(share, "copy_picture", lambda path: copied.append(path.name) or True)
    app.post_card(card, [tmp_path / f"{shape}.png" for shape in share.SHAPES])
    assert opened[0].startswith("https://x.com/intent/post?text=My%20day%20on%20DevQuest")
    assert "\n" not in opened[0] and copied == ["wide.png"]


def test_sharing_somewhere_else_waits_before_copying_the_picture(monkeypatch, tmp_path):
    from devquest import app, share

    copied, pressed = [], []
    monkeypatch.setattr(app.home, "choose", lambda question, options: "Somewhere else")
    monkeypatch.setattr(app.stage, "copy_text", lambda words: None)
    monkeypatch.setattr(app, "prompt", lambda message: pressed.append(message))
    monkeypatch.setattr(share, "caption", lambda card: "words")
    monkeypatch.setattr(share, "copy_picture", lambda path: copied.append(path) or True)
    app.post_card(None, [tmp_path / f"{name}.png" for name in share.SHAPES])
    assert "copy the picture" in pressed[0] and copied == [tmp_path / "square.png"]


def test_blind_75_comes_first_when_the_goal_names_it(data_home):
    from devquest import today

    text = PLAN.replace('text = "Learn things"', 'text = "Finish Blind 75"')
    problems = "".join(
        f'[[topics.problems]]\ntitle = "{name}"\ndifficulty = "easy"\n'
        f'url = "https://leetcode.com/problems/{name}/"\n'
        for name in ("sort-an-array", "two-sum"))
    head, rest = text.split("[[topics.problems]]")
    game = Game(head + problems + rest[rest.index('[[topics]]\nid = "caching"'):])
    assert game.quests()[0]["item"] == "two-sum"
    with db.session() as conn:
        active, _ = plan.load_active(conn, game.now.date())
        today.set_problem_list(conn, active, "neetcode150", game.now.date())
    assert game.quests()[0]["item"] == "sort-an-array"


def test_a_topic_shows_your_links_and_new_ones(game, monkeypatch):
    from devquest import app, study

    text = PLAN.replace('area = "Backend"\n', 'area = "Backend"\n[[topics.resources]]\n'
                        'title = "Mine"\nurl = "https://example.com/mine"\n', 1)
    said = []
    monkeypatch.setattr(app.ui, "say", lambda words="", **how: said.append(words))
    monkeypatch.setattr(study, "find_links", lambda *a, **k: [("New", "https://example.com/new")])
    chat = type("C", (), {"fun": False, "meter": None})()
    app.where_to_learn(chat, plan.parse(text), "caching", "Caching")
    assert "example.com/mine" in "".join(said) and "example.com/new" in "".join(said)
    saved = "- A (x)\n  https://example.com/a  (link not checked)\n"
    assert study.listed(saved) == [("A (x)", "https://example.com/a")]


def test_your_own_problem_set_comes_first(game):
    from devquest import study, today

    found = study.clean_problems([
        {"topic": "graphs", "title": "Course Schedule", "difficulty": "easy",
         "url": "https://leetcode.com/problems/course-schedule"},
        {"topic": "arrays", "title": "Bad", "difficulty": "easy", "url": "https://example.com/x"}])
    assert [(p["slug"], p["difficulty"]) for p in found] == [("course-schedule", "medium")]
    game.quests()
    with db.session() as conn:
        text = plan.add_problems(plan.latest(conn)["toml"], found)
    game.apply(text, use_today=True)
    with db.session() as conn:
        active, _ = plan.load_active(conn, game.now.date())
        today.set_own_set(conn, active, ["course-schedule"], game.now.date())
    first = game.quests()[0]
    assert (first["topic"], first["item_title"]) == ("graphs", "Course Schedule")
    assert [p.title for p in active.topic("arrays").problems] == ["Two Sum"]


def test_setup_asks_which_problem_list(monkeypatch):
    from devquest import app

    with db.session(create=True):
        pass
    asked = []

    def choose(question, options):
        asked.append(question)
        return "Coding interview template" if "start" in question else options[0]

    monkeypatch.setattr(app.home, "choose", choose)
    monkeypatch.setattr(app, "read", lambda *a, **k: "")  # skip the questions
    app.setup()
    assert "problem list" in asked[-2] and "leaderboard" in asked[-1]
    with db.session() as conn:
        assert db.get_meta(conn, "problem_list") == "neetcode150"
        assert db.get_meta(conn, "board_offered").startswith("1 ")  # leaderboards, once


def test_the_list_picks_the_topic_and_waiting_changes_stay_waiting():
    from devquest import study

    extra = ('[[topics]]\nid = "graphs"\ntitle = "Graphs"\narea = "LeetCode"\n'
             '[[topics.problems]]\ntitle = "Clone Graph"\ndifficulty = "medium"\n'
             'url = "https://leetcode.com/problems/clone-graph/"\n')
    text = PLAN.replace('text = "Learn things"', 'text = "Finish Blind 75"') + extra
    game = Game(text)
    assert game.quests()[0]["item"] == "clone-graph"  # arrays comes first, but holds none
    game.apply(text.replace('name = "Test plan"', 'name = "Next plan"'))  # from tomorrow
    found = study.clean_problems([{"topic": "graphs", "title": "Extra", "difficulty": "easy",
                                   "url": "https://leetcode.com/problems/extra/"}])
    with db.session() as conn:
        plan.add_today(conn, found, game.now.date(), game.now)
        today_plan, _ = plan.load_active(conn, game.now.date())
        later, _ = plan.load_active(conn, game.now.date() + timedelta(days=1))
    assert (today_plan.name, later.name) == ("Test plan", "Next plan")
    assert len(today_plan.topic("graphs").problems) == len(later.topic("graphs").problems) == 2


def test_learning_choices_move_to_another_machine(game, tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from devquest import study
    from devquest.cli import app

    monkeypatch.setattr("devquest.cli.now", lambda: game.now)
    assert CliRunner().invoke(app, ["problems", "blind75"]).exit_code == 0
    paths.write_text(study.links_file("Caching"), "- A\n  https://example.com/a\n")
    with db.session() as conn:
        data = transfer.export_data(conn, game.now)
    data["study"]["../escape.md"] = "no"
    monkeypatch.setenv("DEVQUEST_HOME", str(tmp_path / "other"))
    with db.session(create=True) as conn:
        transfer.import_data(conn, data, game.now.date())
        assert db.get_meta(conn, "problem_list") == "blind75"
    assert study.saved_links("Caching") == [("A", "https://example.com/a")]
    assert not (tmp_path / "other" / "escape.md").exists()


def test_patterns_hide_passes_confirm_and_reviews_resolve(tmp_path):
    from devquest import attempts

    problems = "".join(
        f'[[topics.problems]]\ntitle = "P{n}"\ndifficulty = "easy"\n'
        f'url = "https://example.com/p{n}"\n' for n in range(4))
    head, rest = PLAN.split("[[topics.problems]]")
    game = Game(head + problems + rest[rest.index('[[topics]]\nid = "caching"'):])
    first = game.quests()[0]
    assert first["new_pattern"] and not first["pattern_hidden"]
    for n in range(3):
        solution = tmp_path / f"p{n}.py"
        solution.write_text(f"answer = {n}\n")
        game.log("leetcode", topic="arrays", item=f"p{n}", file=str(solution))
    with db.session() as conn:
        assert attempts.standing(conn) == (0, 1)  # three passes on one day prove little
        assert not attempts.ranked_topics(conn, strongest=True)
    game.next_day(3)
    fourth = game.quests()[0]
    assert fourth["pattern_hidden"] and not fourth["new_pattern"]
    due = [d for d in game.due() if d["item"] == "p0"][0]
    assert due["pattern_hidden"] and not due["resolve"]
    game.log("review", topic="arrays", item="p0", notes="Recalled it")
    with db.session() as conn:
        assert attempts.standing(conn) == (1, 0)
    game.next_day(5)
    assert [d["resolve"] for d in game.due() if d["item"] == "p0"] == [True]  # now solve it
    assert not attempts.confirmed([("2031-03-03", "pass"), ("2031-03-04", "miss"),
                                   ("2031-03-06", "pass")])


def test_a_quest_you_cant_solve_counts_hints_and_comes_back(game, monkeypatch):
    from devquest import app

    picks = iter([app.STUCK, app.GAVE_UP])
    monkeypatch.setattr(app.home, "choose", lambda question, options: next(picks))
    monkeypatch.setattr(app, "confirm", lambda question: True)
    monkeypatch.setattr(app, "_now", lambda: game.now)
    monkeypatch.setattr(app, "where_to_learn", lambda *args: None)
    monkeypatch.setattr(app, "_before_solving", lambda *args: True)
    said = []

    class Chat:
        def __init__(self, job, activity, fun=True):
            pass

        def say(self, message, waiting=""):
            said.append(message)

    monkeypatch.setattr(app, "Chat", Chat)
    with db.session() as conn:
        current, sha = plan.load_active(conn, game.now.date())
    app.code(current, sha, game.quests()[0])

    with db.session() as conn:
        saved = conn.execute("SELECT result, hints, base_xp FROM attempts").fetchone()
    assert tuple(saved) == ("miss", 1, 0)
    assert "hint" in said[-2] and "Teach me" in said[-1]
    game.next_day()
    assert [d["item"] for d in game.due()] == ["two-sum"]


def test_a_second_tutor_leaves_the_first_ones_instructions(data_home, monkeypatch):
    from devquest import tutor

    monkeypatch.setattr(tutor.shutil, "which", lambda name: name)
    lesson, search = tutor.Tutor("Teach."), tutor.Tutor("Find links.")
    assert paths.read_text(lesson.prompt_file) == "Teach."
    assert lesson.prompt_file != search.prompt_file


def test_a_dragged_in_path_keeps_working_in_quotes(tmp_path):
    from devquest import sources

    file = tmp_path / "my notes.txt"
    file.write_text("hello", encoding="utf-8")
    for given in (str(file), f'"{file}"', f"'{file}'"):
        assert sources.read(f" {given} ") == "hello"


def test_a_file_named_in_a_message_is_found(tmp_path):
    from devquest import sources

    resume = tmp_path / "my resume.pdf"
    notes_file = tmp_path / "notes.txt"
    for file in (resume, notes_file):
        file.write_text("x")
    said = f'I\'m after a backend role, see "{resume}" and @{notes_file}. Don\'t skip SQL'
    assert sources.mentioned(said) == [resume, notes_file]
    assert sources.mentioned(f"here is '{resume}'") == [resume]
    assert not sources.mentioned("I can't use e.g. the docs.md file")


def test_the_template_can_be_fitted_and_still_takes_your_own_problems():
    from importlib import resources

    text = (resources.files("devquest") / "data" / "templates" / "interview-prep.toml").read_text(
        encoding="utf-8")
    fitted = plan.tailor(text, [{"title": "React rendering", "area": "Frontend"}], ["logging"],
                         ["leetcode", "concept"], 'Frontend "senior" roles', None)
    new = plan.parse(fitted)
    assert new.topic("react-rendering") and not new.topic("logging")
    assert [t.id for t in new.tasks] == ["leetcode", "concept"]
    assert "Frontend" in new.task("concept").areas
    added = plan.parse(plan.add_problems(fitted, [
        {"topic": "arrays-hashing", "title": "Extra", "difficulty": "easy",
         "url": "https://leetcode.com/problems/extra/"}]))
    before = new.topic("arrays-hashing").problems
    assert added.topic("arrays-hashing").problems[:-1] == before


def test_the_reminder_touches_only_its_own_hook(game, tmp_path, monkeypatch):
    import json

    from devquest import nudge

    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    monkeypatch.delenv(nudge.INSIDE, raising=False)
    mine = {"model": "x", "hooks": {"SessionStart": [
        {"hooks": [{"type": "command", "command": "echo mine"}]}]}}
    paths.write_text(nudge.settings_file(), json.dumps(mine))
    old = {"hooks": [{"type": "command", "command": "quest nudge show"}]}
    paths.write_text(nudge.settings_file(), json.dumps(
        {**mine, "hooks": {"SessionStart": [*mine["hooks"]["SessionStart"], old, old]}}))
    nudge.turn_on(game.now)  # replaces what was there, however it got there
    nudge.turn_on(game.now)
    assert nudge.is_on() and len(json.loads(paths.read_text(nudge.settings_file()))
                                 ["hooks"]["SessionStart"]) == 2
    nudge.turn_off(game.now)
    assert json.loads(paths.read_text(nudge.settings_file())) == mine
    day = game.now.date()
    assert "2 quests left" in nudge.line(day)
    assert nudge.line(day) == ""  # once a day
    paths.write_text(nudge.settings_file(), "{ not json")
    with pytest.raises(DevQuestError, match="left alone"):
        nudge.turn_on(game.now)


def test_submitted_code_is_asked_of_the_leetcode_server(tmp_path, monkeypatch):
    import sys

    from devquest import arena

    server = tmp_path / "server.py"
    server.write_text("""import json, sys
for line in sys.stdin:
    ask = json.loads(line)
    if ask.get("id") == 2:
        detail = {"code": "def two_sum(): " + str(ask["params"]["arguments"]["id"])}
        text = json.dumps({"detail": detail}) if detail["code"].endswith("7") else "no"
        print("a log line")
        print(json.dumps({"id": 2, "result": {"content": [{"text": text}]}}), flush=True)
""", encoding="utf-8")
    monkeypatch.setattr(arena, "_server", lambda session: ([sys.executable, str(server)], None))
    assert arena.submitted_code("7", "cookie") == "def two_sum(): 7"
    with pytest.raises(DevQuestError, match="cookie may have expired"):
        arena.submitted_code("8", "cookie")


def test_version_is_printed():
    from typer.testing import CliRunner

    from devquest import cli, update

    done = CliRunner().invoke(cli.app, ["--version"])
    assert done.exit_code == 0 and done.output.strip() == f"DevQuest {update.current()}"


def test_undo_takes_back_xp_level_quest_and_proof(game, tmp_path):
    game.quests()
    solution = tmp_path / "two_sum.py"
    solution.write_text("def two_sum(): ...\n")
    solved = game.log("leetcode", topic="arrays", item="two-sum", file=str(solution))
    assert game.progress().level == 2
    with db.session() as conn:
        assert attempts.describe(conn)["xp"] == 30
        attempts.undo(conn, solved.id[:8])
        with pytest.raises(DevQuestError, match="Nothing to undo"):
            attempts.describe(conn)
    assert (game.progress().xp, game.progress().level) == (0, 1)
    assert [q["done"] for q in game.quests()] == [False, False]
    assert game.log("leetcode", topic="arrays", item="two-sum", file=str(solution)).xp == 30

    first = game.log("concept", topic="caching", notes="First go")
    game.log("concept", topic="queues", notes="Second go")
    with db.session() as conn:
        attempts.undo(conn, first.id)
    assert game.quests()[1]["done"]  # the other concept ticks the quest instead


def test_an_open_quest_stops_the_install_before_it_changes_anything(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    import install

    monkeypatch.setattr(install.shutil, "which", lambda name: name)
    monkeypatch.setattr(install, "still_open", lambda uv: True)
    monkeypatch.setattr(install.subprocess, "run", lambda *a, **k: pytest.fail("uv was run"))
    with pytest.raises(SystemExit, match="Nothing was changed"):
        install.install_cli()


def test_doctor_knows_the_installed_skills(game, tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root))
    import build_skills
    import install
    from devquest import doctor, tutor, update

    assert list(doctor.SKILLS) == build_skills.names()
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    monkeypatch.setattr(update, "current", lambda: project["version"])
    monkeypatch.setattr(update, "fetch", lambda: "")
    monkeypatch.setattr(tutor, "signed_in", lambda: True)
    monkeypatch.setattr(shutil, "which", lambda name: name)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    found = {c.name: c for c in doctor.run()}
    assert doctor.passed(list(found.values()))
    assert "missing" in found["Skills for Claude Code"].detail
    install.install_skills()
    assert {c.name: c for c in doctor.run()}["Skills for Claude Code"].ok


def test_card_text_gets_a_font_that_can_show_it():
    from devquest import share

    assert share._font(20, text="Привет, Ελλάδα").getname()[0] == "Noto Sans"
    assert share._font(20, text="Plain words").getname()[0] == "Poppins"
    assert share._font(20, text="नमस्ते").getname()[0] == "Poppins"


def test_notes_on_a_quest_topic_and_a_new_one(game):
    with db.session() as conn:
        arrays = notes.topic_for(conn, "ARRAYS", game.now.date())
        new = notes.topic_for(conn, "Bloom filters", game.now.date())
        with pytest.raises(DevQuestError, match="letters"):
            notes.topic_for(conn, "???", game.now.date())
    assert (arrays["id"], new["id"], new["source"]) == ("arrays", "bloom-filters", "user")
    notes.add("arrays", "Arrays", "Two pointers\n## not a date", game.now.date())
    notes.add("arrays", "Arrays", "Prefix sums", game.now.date())
    assert notes.counts() == {"arrays": 2}
    assert "## not a date" in notes.read("arrays")
    assert game.progress().xp == 0
    with pytest.raises(DevQuestError, match="topic id"):
        notes.file("../plan")


def test_notes_move_with_an_export(game):
    notes.add("arrays", "Arrays", "Here already", game.now.date())
    with db.session() as conn:
        data = transfer.export_data(conn, game.now)
    data["notes"]["arrays"] += "\n## 2020-01-01\nFrom the other machine\n"
    for _ in range(2):  # a second import adds nothing
        with db.session() as conn:
            transfer.import_data(conn, data, game.now.date())
    assert notes.counts() == {"arrays": 2}
    assert "From the other machine" in notes.read("arrays")


def test_the_card_opens_with_open_on_a_mac(monkeypatch, tmp_path):
    from devquest import share

    ran = []
    monkeypatch.setattr(share, "os", type("os", (), {"name": "posix"}))
    monkeypatch.setattr(share.sys, "platform", "darwin")
    monkeypatch.setattr(share.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(share.subprocess, "Popen", lambda args, **kwargs: ran.append(args[0]))
    assert share.show(tmp_path / "card.png")
    assert ran == ["/usr/bin/open"]


def test_editing_notes_keeps_a_backup_and_every_line(game):
    notes.add("arrays", "Arrays", "First line\n\nSecond line", game.now.date())
    assert notes.read("arrays").endswith("First line\n\nSecond line")
    notes.replace("arrays", "Arrays", "Rewritten without a date\nTwo lines", game.now.date())
    assert notes.read("arrays") == f"## {game.now.date()}\nRewritten without a date\nTwo lines"
    assert "First line" in next(paths.backups().glob("note-arrays-*.md")).read_text("utf-8")


def test_the_note_editor_takes_new_lines_and_saves_on_ctrl_s():
    from prompt_toolkit.application import create_app_session
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.output import DummyOutput

    from devquest import app

    with create_pipe_input() as typed, create_app_session(input=typed, output=DummyOutput()):
        typed.send_text(" more\r\rlast\x13")
        assert app.write_note("kept") == "kept more\n\nlast"
        typed.send_text("dropped\x03")
        assert app.write_note() is None


def test_notes_from_the_claude_app_are_added_once(game):
    data = {"format": "devquest-results", "version": 1,
            "topic_notes": [{"topic": "caching", "date": str(game.now.date()), "text": "Jitter"}]}
    added = []
    for _ in range(2):
        with db.session() as conn:
            added.append(transfer.import_results(conn, data, game.now).notes)
    assert added == [1, 0]
    assert notes.read("caching").endswith("Jitter")


def test_chat_commands_run_without_claude_or_clearing(game, monkeypatch, capsys):
    from devquest import app, chat, cli

    class Session:
        commands, id, model = [], "", "sonnet"
        meter = type("Meter", (), {"line": lambda self: ""})()

        def __init__(self, *args): pass
        def start(self): pass
        def close(self): pass
        def send(self, text): raise AssertionError(f"sent to Claude: {text}")

    typed = iter(["/stats", "/note caching", "/exit"])
    keys = type("Keys", (), {"prompt": lambda self, *a, **k: next(typed)})
    cleared = []
    monkeypatch.setattr(chat, "PromptSession", lambda **kwargs: keys())
    monkeypatch.setattr(chat.engine, "Session", Session)
    monkeypatch.setattr(chat.home, "interactive", lambda: True)
    monkeypatch.setattr(chat, "trusted", lambda folder: True)
    monkeypatch.setattr(cli, "now", lambda: game.now)
    monkeypatch.setattr(app, "write_note", lambda text="": "From the chat")
    monkeypatch.setattr(chat.ui.Console, "clear", lambda self, home=True: cleared.append(1))
    chat.run()
    assert notes.read("caching").endswith("From the chat")
    assert "TODAY'S QUESTS" in capsys.readouterr().out
    assert len(cleared) == 1  # only when the chat opened


def _play_on_the_screen(monkeypatch, game, tutor, keys):
    """Run the game on the fullscreen display, typing `keys` as each question opens."""
    import threading
    import time

    from prompt_toolkit.application import create_app_session
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.output import DummyOutput

    from devquest import app, cli, home, stage

    monkeypatch.setattr(app, "Tutor", tutor)
    monkeypatch.setattr(cli, "now", lambda: game.now)
    monkeypatch.setattr(home, "interactive", lambda: True)
    monkeypatch.setattr(stage, "wanted", lambda: True)
    monkeypatch.setenv("NO_COLOR", "1")  # no animations to wait for
    waiting = list(keys)

    with create_pipe_input() as typed, create_app_session(input=typed, output=DummyOutput()):
        def player():
            answered = None
            deadline = time.monotonic() + 15
            while waiting and time.monotonic() < deadline:
                screen = stage.active
                question = screen._current if screen else None
                busy = waiting[0] == "\x03"  # pressed while Pip is thinking, not as an answer
                if busy and tutor.thinking.is_set():
                    typed.send_text(waiting.pop(0))
                elif not busy and question and question.reply and question.reply is not answered:
                    answered = question.reply
                    typed.send_text(waiting.pop(0))
                time.sleep(0.01)

        threading.Thread(target=player, daemon=True).start()
        app.play()
    assert not waiting and stage.active is None


def _fake_tutor(think: bool = False):
    import threading

    from devquest import stage

    class Fake:
        thinking = threading.Event()
        sent = []

        def __init__(self, instructions, model, meter):
            self.model = model

        def ask(self, message, schema=None):
            Fake.sent.append(message)
            if think:
                Fake.thinking.set()
                stage.active.sleep(10)
            found = {"result": "pass", "feedback": "Clear.", "summary": "Explained it."}
            return {"result": "ASK: What is a cache?", "structured_output": found}

    return Fake


# "What next?" today's quests, "Which quest?" the second, "How to start?" interview now
_TO_A_CONCEPT = ["\r", "2\r", "3\r"]


def test_a_quest_on_the_fullscreen_display(game, monkeypatch):
    tutor = _fake_tutor()
    game.quests()
    _play_on_the_screen(monkeypatch, game, tutor, [
        *_TO_A_CONCEPT, "a copy\x0akept close\r", "to save time\r",
        "\x1b",  # "Which quest?" back
        "\r",  # the one-time leaderboard offer: skip
        "\r",  # Press Enter to continue
        "\x1b",  # "What next?" leave
    ])
    assert any("a copy\nkept close" in message for message in tutor.sent)
    assert [q["done"] for q in game.quests()] == [False, True]
    assert game.progress().xp == 20


def test_ctrl_c_while_pip_thinks_leaves_and_saves_nothing(game, monkeypatch):
    game.quests()
    _play_on_the_screen(monkeypatch, game, _fake_tutor(think=True),
                        [*_TO_A_CONCEPT, "\x03", "\r", "\x1b"])
    assert game.progress().xp == 0


def test_an_error_closes_the_screen_and_is_reported():
    from prompt_toolkit.application import create_app_session
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.output import DummyOutput

    from devquest import stage

    def broken():
        raise DevQuestError("boom")

    with create_pipe_input() as typed, create_app_session(input=typed, output=DummyOutput()):
        with pytest.raises(DevQuestError, match="boom"):
            stage.run(broken)
    assert stage.active is None

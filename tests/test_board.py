import json
import socket
import time

from typer.testing import CliRunner

from devquest import DevQuestError, board, db, paths, transfer
from devquest.cli import app


def sign_in(monkeypatch, url="http://127.0.0.1:9"):
    monkeypatch.setenv("DEVQUEST_BOARD_URL", url)
    board.save_sign_in({"token": "secret-token-for-the-test", "user": 7, "handle": "tester"})


def test_only_dates_kinds_and_scrambled_ids_are_sent(game, monkeypatch):
    saved = game.log("concept", topic="caching", notes="Private thoughts")
    sent = []
    sign_in(monkeypatch)
    monkeypatch.setattr(board, "call", lambda method, path, body=None, **kw: sent.append(body))
    board.sync(game.now.date())
    board.sync(game.now.date(), force=True)  # nothing changed, so nothing goes
    assert len(sent) == 1
    [entry] = sent[0]["entries"]
    assert set(entry) == {"id", "day", "kind"} and entry["kind"] == "concept"
    assert saved.id.replace("-", "") not in entry["id"]
    text = json.dumps(sent).lower()
    assert "caching" not in text and "private thoughts" not in text
    with db.session() as conn:
        exported = json.dumps(transfer.export_data(conn, game.now))
    assert "secret-token" not in exported and "board_" not in exported


def test_a_silent_server_neither_breaks_nor_stalls_a_command(game, monkeypatch):
    game.log("concept", topic="caching", notes="Something")
    monkeypatch.setattr(board, "QUICK", 0.5)  # the same behaviour, without the wait
    with socket.socket() as silent:
        silent.bind(("127.0.0.1", 0))
        silent.listen()  # accepts the connection and never answers
        sign_in(monkeypatch, f"http://127.0.0.1:{silent.getsockname()[1]}")
        started = time.monotonic()
        board.after_command(["log"])
        assert time.monotonic() - started < board.QUICK + 1
        started = time.monotonic()
        board.after_command(["log"])  # tried a moment ago, so not again
        assert time.monotonic() - started < 1
    monkeypatch.setenv("DEVQUEST_BOARD_URL", "https://elsewhere.example")
    assert not board.token()  # a sign-in goes only to the server that made it


def test_opting_in_needs_the_player_at_a_terminal(game, monkeypatch):
    monkeypatch.setattr(board, "call", lambda *a, **k: (_ for _ in ()).throw(AssertionError))
    for command in (["board", "on"], ["group", "create", "Friends"], ["group", "join", "CODE"]):
        result = CliRunner().invoke(app, command)
        assert isinstance(result.exception, DevQuestError)
        assert "terminal" in str(result.exception)
    assert not (paths.home() / "board.token").exists()

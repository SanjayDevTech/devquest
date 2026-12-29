"""Check proof of work: a commit, a passing test command or a solution file.

Commands run with an argument list, never through a shell.
"""

import hashlib
import os
import re
import shlex
import shutil
import subprocess
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from . import DevQuestError

TEST_TIMEOUT = 600


@dataclass(frozen=True)
class Proof:
    kind: str
    fingerprint: str
    detail: str


def _digest(*parts: bytes) -> str:
    result = hashlib.sha256()
    for part in parts:
        result.update(len(part).to_bytes(8, "big"))
        result.update(part)
    return result.hexdigest()


def _git(folder: Path, *args: str) -> subprocess.CompletedProcess:
    git = shutil.which("git")
    if not git:
        raise DevQuestError("git wasn't found on PATH, so a commit can't be checked.")
    return subprocess.run([git, "-C", str(folder), *args], capture_output=True, check=False)


def _folder(path: str) -> Path:
    folder = Path(path).expanduser().resolve()
    if not folder.is_dir():
        raise DevQuestError(f"Folder not found: {folder}")
    return folder


def commit(commit_hash: str, repo: str, since: date) -> Proof:
    folder = _folder(repo)
    if not re.fullmatch(r"[0-9a-fA-F]{7,64}", commit_hash):
        raise DevQuestError("A commit hash is 7 or more letters a-f and digits.")
    found = _git(folder, "rev-parse", "--verify", "--quiet", f"{commit_hash}^{{commit}}")
    if found.returncode != 0:
        raise DevQuestError(f"Commit {commit_hash} doesn't exist in {folder}")
    full = found.stdout.decode().strip()
    changed = _git(folder, "show", "-m", "--first-parent", "--format=", "--name-only", full)
    if not changed.stdout.strip():
        raise DevQuestError(f"Commit {commit_hash} changes no files, so it proves no work.")
    when = _git(folder, "show", "-s", "--format=%ct", full).stdout.decode().strip()
    made = date.fromtimestamp(int(when))
    if made < since:
        raise DevQuestError(f"Commit {commit_hash} was made on {made}, before the task on {since}.")
    return Proof("commit", f"commit:{full}", f"{full} in {folder}")


def solution_file(path: str) -> Proof:
    file = Path(path).expanduser().resolve()
    if not file.is_file():
        raise DevQuestError(f"Solution file not found: {file}")
    content = file.read_bytes().replace(b"\r\n", b"\n")
    if not content.strip():
        raise DevQuestError(f"Solution file is empty: {file}")
    return Proof("file", f"file:{_digest(content)}", str(file))


def split_command(command: str) -> list[str]:
    """Split a command into arguments, keeping Windows backslashes."""
    windows = os.name == "nt"
    try:
        args = shlex.split(command, posix=not windows)
    except ValueError as error:
        raise DevQuestError(f"Can't read the test command: {error}") from None
    if windows:
        args = [a[1:-1] if len(a) > 1 and a[0] == a[-1] and a[0] in "\"'" else a for a in args]
    if not args:
        raise DevQuestError("The test command is empty.")
    return args


def _git_state(folder: Path) -> bytes:
    """What the code looks like now: the commit plus any uncommitted changes."""
    if not shutil.which("git"):
        return b""
    head = _git(folder, "rev-parse", "HEAD")
    if head.returncode != 0:
        return b""
    parts = [head.stdout, _git(folder, "diff", "HEAD", "--no-ext-diff", ".").stdout]
    others = _git(folder, "ls-files", "--others", "--exclude-standard", "-z").stdout
    for name in sorted(others.split(b"\0")):
        file = folder / os.fsdecode(name)
        if name and file.is_file():
            parts += [name, file.read_bytes()]
    return _digest(*parts).encode()


def test_command(command: str, folder: str) -> Proof:
    where = _folder(folder)
    args = split_command(command)
    program = shutil.which(args[0]) or (str(where / args[0]) if (where / args[0]).is_file()
                                        else None)
    if not program:
        raise DevQuestError(f"Command not found: {args[0]}")
    # Taken before the run, so files the tests create don't make the state look new.
    state = _git_state(where)
    try:
        done = subprocess.run([program, *args[1:]], cwd=where, capture_output=True,
                              check=False, timeout=TEST_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise DevQuestError(f"The test command ran over {TEST_TIMEOUT // 60} minutes.") from None
    except OSError as error:
        raise DevQuestError(f"Couldn't run the test command: {error}") from None
    if done.returncode != 0:
        output = (done.stdout + done.stderr).decode("utf-8", "replace").strip()
        tail = "\n".join(output.splitlines()[-15:])
        raise DevQuestError(f"The test command failed (exit {done.returncode}).\n{tail}")
    fingerprint = _digest(" ".join(args).encode(), os.path.normcase(str(where)).encode(), state)
    return Proof("test", f"test:{fingerprint}", f"{command} in {where}")


def summary(task_type: str, topic: str, item: str, text: str, day: str) -> Proof:
    """A saved summary as proof. Reviews repeat over time, so theirs include the day."""
    words = " ".join(text.split()).lower()
    parts = [task_type, topic, item, words] + ([day] if task_type == "review" else [])
    return Proof("summary", f"summary:{_digest(*(p.encode() for p in parts))}", "")


def check(required: str, *, commit_hash: str | None, repo: str | None, test: str | None,
          test_dir: str | None, file: str | None, since: date) -> Proof:
    """Verify the one proof given for a code task against what the task allows."""
    given = [kind for kind, value in (("commit", commit_hash), ("test", test), ("file", file))
             if value]
    allowed = ("commit", "test", "file") if required == "code" else (required,)
    options = {"commit": "--commit HASH --repo FOLDER", "test": "--test \"COMMAND\" --dir FOLDER",
               "file": "--file PATH"}
    wanted = " or ".join(options[k] for k in allowed)
    if len(given) != 1:
        raise DevQuestError(f"A pass needs one proof: {wanted}")
    if given[0] not in allowed:
        raise DevQuestError(f"This task needs: {wanted}")
    if commit_hash:
        return globals()["commit"](commit_hash, repo or ".", since)
    if test:
        return test_command(test, test_dir or ".")
    return solution_file(file)

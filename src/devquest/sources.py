"""Read what the player points at, so it can be handed to Claude, which has no tools."""

import io
import re
import shutil
import subprocess
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

from . import DevQuestError, paths

LIMIT = 60_000  # characters sent to Claude


class _Text(HTMLParser):
    """Visible text, keeping where each link points (problem lists need them)."""

    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        href = dict(attrs).get("href") if tag == "a" else None
        if href and href.startswith("http"):
            self.parts.append(f"<{href}>")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.parts.append(data.strip())


def _clip(text: str) -> str:
    if not text.strip():
        raise DevQuestError("There's no readable text there. Paste it instead.")
    return text if len(text) <= LIMIT else text[:LIMIT] + "\n[cut: too long]"


def _pdf(data, name: str) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        return _clip("\n".join(p.extract_text() or "" for p in PdfReader(data).pages))
    except (PyPdfError, OSError, ValueError) as error:
        raise DevQuestError(f"Couldn't read that PDF ({name}): {error}") from None


def unquote(path: str) -> str:
    """A typed or dragged-in path, without the quotes a terminal puts around it."""
    path = path.strip()
    if len(path) > 1 and path[0] == path[-1] and path[0] in "'\"":
        return path[1:-1]
    return path


# A path in a sentence: quoted, after @, or a bare word ending like a document.
MENTION = re.compile(r"""@?"([^"\n]+)"|(?<!\S)@?'([^'\n]+)'(?!\w)|(?<!\S)@(\S+)"""
                     r"""|(?<!\S)(\S+\.(?:pdf|txt|md))(?!\w)""", re.IGNORECASE)


def mentioned(message: str) -> list[Path]:
    """The files a message names, if they are there."""
    found: dict[Path, None] = {}
    for groups in MENTION.findall(message):
        name = next(g for g in groups if g)
        for candidate in (name.rstrip(".,;:!?)"), name):
            try:
                file = Path(candidate).expanduser()
                if file.is_file():
                    found[file] = None
                    break
            except (OSError, ValueError):
                pass
    return list(found)


def read(source: str) -> str:
    """The text of a web link, PDF or text file."""
    source = unquote(source)
    if source.startswith(("http://", "https://")):
        request = urllib.request.Request(source, headers={"User-Agent": "devquest"})
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                raw = response.read(10_000_000)
        except (urllib.error.URLError, OSError, ValueError) as error:
            raise DevQuestError(f"Couldn't open that link: {error}") from None
        if raw.startswith(b"%PDF"):
            return _pdf(io.BytesIO(raw), source)
        parser = _Text()
        parser.feed(raw.decode("utf-8", "replace"))
        return _clip("\n".join(parser.parts))
    file = Path(source).expanduser()
    if not file.is_file():
        raise DevQuestError(f"File not found: {file}")
    if file.suffix.lower() == ".pdf":
        return _pdf(file, file.name)
    try:
        return _clip(paths.read_text(file))
    except (OSError, UnicodeDecodeError):
        raise DevQuestError(f"Can't read {file} as text.") from None


def commit_text(commit_hash: str, repo: str) -> str:
    git = shutil.which("git")
    if not git:
        raise DevQuestError("git wasn't found on PATH.")
    done = subprocess.run(
        [git, "-C", str(Path(repo).expanduser()), "show", "--no-ext-diff", "--no-textconv",
         "--stat", "--patch", commit_hash, "--"], capture_output=True, check=False)
    if done.returncode != 0:
        raise DevQuestError(f"Can't read commit {commit_hash} in {repo}.")
    return _clip(done.stdout.decode("utf-8", "replace"))

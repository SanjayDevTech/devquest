"""Check the problem links in the templates against LeetCode. Run by hand:

    uv run python tests/check_links.py

It asks for each problem's public title and difficulty, with no account or cookie, one request
every two seconds. LeetCode's terms forbid automated access, so it stops as soon as it is
refused. pytest does not collect it, and players never run it.
"""

import json
import sys
import time
import tomllib
import urllib.error
import urllib.request
from importlib import resources

from devquest import leetcode

QUERY = "query q($titleSlug: String!) { question(titleSlug: $titleSlug) { title difficulty } }"
PAUSE = 2.0


def problems() -> list[dict]:
    found = []
    folder = resources.files("devquest") / "data" / "templates"
    for file in folder.iterdir():
        if file.name.endswith(".toml"):
            for topic in tomllib.loads(file.read_text(encoding="utf-8")).get("topics", []):
                found += [p for p in topic.get("problems", []) if leetcode.slug(p.get("url", ""))]
    return found


def look_up(slug: str) -> dict | None:
    body = json.dumps({"query": QUERY, "variables": {"titleSlug": slug}})
    request = urllib.request.Request(leetcode.URL, data=body.encode(), headers={
        "Content-Type": "application/json", "User-Agent": "devquest"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)["data"]["question"]


def main() -> int:
    listed, wrong, checked = problems(), 0, 0
    for problem in listed:
        slug = leetcode.slug(problem["url"])
        try:
            real = look_up(slug)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as error:
            print(f"Stopped at {slug}: {error}")
            break
        checked += 1
        if real is None:
            print(f"MISSING     {slug}")
            wrong += 1
        else:
            if real["title"] != problem["title"]:
                print(f"TITLE       {slug}: '{problem['title']}' is '{real['title']}'")
                wrong += 1
            level = real["difficulty"].lower()
            if level != problem["difficulty"]:
                print(f"DIFFICULTY  {slug}: {problem['difficulty']} is {level}")
                wrong += 1
        time.sleep(PAUSE)
    print(f"Checked {checked} of {len(listed)} links. {wrong} to fix.")
    return 1 if wrong or checked < len(listed) else 0


if __name__ == "__main__":
    sys.exit(main())

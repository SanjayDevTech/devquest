"""Problems for a coding topic whose plan names none, so a quest always has one to open.

A plan made by chatting rarely lists problems. The built-in lists stand in, matched by the
topic's id or title.
"""

import re
import tomllib
from functools import cache
from importlib import resources

CODING = re.compile(r"leetcode|dsa|coding|algorithm|data.?structure", re.IGNORECASE)
OTHER_NAMES = {
    "stack-queue": "stack", "stacks-and-queues": "stack", "stacks": "stack",
    "linked-lists": "linked-list", "heaps": "heap", "priority-queue": "heap",
    "graph": "graphs", "tree": "trees", "trie": "tries", "dp": "dynamic-programming",
    "dp-1d": "dynamic-programming", "1d-dp": "dynamic-programming", "2d-dp": "dp-2d",
    "arrays": "arrays-hashing", "arrays-and-strings": "arrays-hashing",
    "hashing": "arrays-hashing",
}


@cache
def _lists() -> dict[str, list[dict]]:
    """Pattern id to its problems, from the template and the extra file."""
    found = {}
    for name in ("templates/interview-prep.toml", "more_problems.toml"):
        text = resources.files("devquest").joinpath("data", name).read_text(encoding="utf-8")
        for topic in tomllib.loads(text)["topics"]:
            if topic.get("problems"):
                found[topic["id"]] = topic["problems"]
    return found


@cache
def blind75() -> frozenset[str]:
    text = resources.files("devquest").joinpath("data", "more_problems.toml").read_text(
        encoding="utf-8")
    return frozenset(tomllib.loads(text)["blind75"])


def known() -> dict[str, dict]:
    """Every built-in problem, by its name in the link."""
    return {p["url"].rstrip("/").split("/")[-1]: p for group in _lists().values() for p in group}


def _key(words: str) -> str:
    return "-".join(re.findall(r"[a-z0-9]+", words.lower().replace("&", " and ")))


def problems(topic_id: str, title: str, area: str) -> list[dict]:
    """The problems to stand in for this topic, or none when it isn't a coding topic.

    A coding topic that matches no pattern, such as timed mocks, gets every medium one.
    """
    if not CODING.search(area):
        return []
    lists = _lists()
    for name in (topic_id, _key(title), _key(title).replace("-and-", "-")):
        found = lists.get(OTHER_NAMES.get(name, name))
        if found:
            return found
    mediums = {p["url"]: p for group in lists.values() for p in group
               if p["difficulty"] == "medium"}
    return list(mediums.values())

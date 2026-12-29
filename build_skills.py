"""Build each SKILL.md from its source file and the shared rules."""

from pathlib import Path

SOURCES = Path(__file__).resolve().parent / "skills"
PLANNING = ("quest-setup", "quest-plan")
# These don't get the teaching rules: planning skills, and the check, which allows no hints.
NO_TEACHING = (*PLANNING, "quest-check", "quest-menu")
PARTIALS = ("shared_rules", "cli_rules", "plan_format", "results_format")
MARKER = "<!-- teaching -->\n"


def read(name: str) -> str:
    return (SOURCES / f"{name}.md").read_text(encoding="utf-8").replace("\r\n", "\n")


def shared_rules(teaching: bool) -> str:
    common, extra = read("shared_rules").split(MARKER)
    return common + extra if teaching else common


def names() -> list[str]:
    return sorted(p.stem for p in SOURCES.glob("*.md")
                  if p.stem not in PARTIALS and p.stem != "devquest")


def build(name: str) -> dict[str, str]:
    """The files of one installed Claude Code skill, by file name."""
    rules = shared_rules(name not in NO_TEACHING) + read("cli_rules")
    files = {"SKILL.md": read(name).rstrip("\n") + "\n\n" + rules}
    if name in PLANNING:
        files["plan-format.md"] = read("plan_format")
    return files

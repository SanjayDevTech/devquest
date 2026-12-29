"""Install DevQuest: the `quest` command and its Claude Code skills.

Run with: uv run install.py
Safe to run again. A skill folder that DevQuest didn't create is never touched.
"""

import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import build_skills

ROOT = Path(__file__).resolve().parent
MARKER = ".devquest-skill"


def skills_folder() -> Path:
    config = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(config) if config else Path.home() / ".claude") / "skills"


def install_cli() -> None:
    uv = shutil.which("uv")
    if not uv:
        sys.exit("uv wasn't found on PATH. Install it from https://docs.astral.sh/uv/")
    command = [uv, "tool", "install", "--force", "--reinstall", str(ROOT)]
    if subprocess.run(command, check=False).returncode != 0:
        sys.exit("Couldn't install the quest command. If quest is running, close it and retry.")


def version() -> str:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    return project["version"]


def install_skills() -> None:
    made = f"Created by DevQuest's install.py.\nversion {version()}\n"
    for name in build_skills.names():
        folder = skills_folder() / name
        if folder.exists() and not (folder / MARKER).is_file():
            print(f"SKIPPED {name}: a skill with that name already exists at {folder}, "
                  "and DevQuest didn't create it. Rename or remove it, then run this again.")
            continue
        folder.mkdir(parents=True, exist_ok=True)
        files = build_skills.build(name) | {MARKER: made}
        for filename, text in files.items():
            (folder / filename).write_text(text, encoding="utf-8", newline="\n")
        print(f"Installed skill /{name}")


def main() -> None:
    install_cli()
    install_skills()
    if not shutil.which("quest"):
        print("The quest command isn't on PATH yet. Run: uv tool update-shell, "
              "then open a new terminal.")
    print("Done. Next, run: quest")


if __name__ == "__main__":
    main()

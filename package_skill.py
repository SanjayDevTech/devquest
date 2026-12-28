"""Build dist/devquest.zip, the skill to upload to the Claude app.

Run with: uv run package_skill.py
"""

import zipfile
from pathlib import Path

import build_skills

ROOT = Path(__file__).resolve().parent


def files() -> dict[str, str]:
    skill = build_skills.read("devquest").rstrip("\n") + "\n\n" + build_skills.shared_rules(True)
    return {
        "devquest/SKILL.md": skill,
        "devquest/plan-format.md": build_skills.read("plan_format"),
        "devquest/results-format.md": build_skills.read("results_format"),
    }


def main() -> None:
    target = ROOT / "dist" / "devquest.zip"
    target.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in files().items():
            archive.writestr(name, text)
    print(f"Created {target}")


if __name__ == "__main__":
    main()

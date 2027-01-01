## Windows and Linux

- Use `pathlib` for every path. No hardcoded paths, shell scripts or OS-only commands.
- Use `platformdirs` for the database folder.
- macOS is supported without having been tested: keep OS branches POSIX-friendly, open files with `open`, and say in the README that it is untested. The website lists it with Windows and Linux, by the owner's choice.
- Everything must work the same in PowerShell, cmd and Linux shells. Give commands in the README and in messages that work in all of them, or show each version.
- Find `claude`, `git` and `uv` with `shutil.which`, because on Windows they can be `.exe` or `.cmd` files.
- Run git and test commands through `subprocess` with an argument list. Never use `shell=True`.
- Read and write all files as UTF-8.
- If a terminal can't show a symbol, fall back to plain text instead of crashing.
- Write `install.py`, run with `uv run install.py`. It installs the CLI with `uv tool install` and copies the skills. Don't use symlinks. It must be safe to run twice and must never overwrite a skill it didn't create.
- Also installable with `npx github:OWNER/REPO` (a small Node script that runs `install.py`), and by asking Claude Code to follow `INSTALL.md`.

## Git and line endings

Files must always be committed and pushed with LF line endings, from both Windows and Linux.

- Before the first commit, add a `.gitattributes` file containing exactly:

  ```gitattributes
  * text=auto eol=lf
  ```

- Write files from Python with `newline="\n"`.
- Before finishing, run `git ls-files --eol` and confirm that no text file shows `i/crlf` or `i/mixed`.
- Don't change my global git settings.
- Commit after each working part, with short, clear messages. Don't push. I'll do that.

## Testing

Keep tests few and useful.

- Write automated tests only where a bug would lose data or quietly give wrong results: scheduling, streaks, XP, levels and proof, applying a plan without losing history, and import without duplicates.
- Don't test text, colours, animations, simple getters, or what Typer, Rich and SQLite already do. Don't aim for a coverage number.
- Prefer one test of a full flow over many tiny ones. Aim for about 40 tests in the whole project.
- Run tests only after a major step, such as finishing a phase or changing the database, XP or plan logic. Don't run them after every edit.
- If a test fails, fix it and rerun only that test, then run the full suite once.
- The whole suite should finish in under 20 seconds.
- Before each commit run `uv run ruff check .`, `uv run pyright` and `uv run pytest`. Pyright's settings are in `pyproject.toml`.

## Sharing with friends

- Friends clone the repo, run `uv run install.py`, then `quest`. They need their own Claude plan.
- The repo must never contain anyone's plan, progress, notes, name or local paths.
- The README has a short "Use it yourself" section, including the chat skill.

## Done when

Check these once at the end of the phase they belong to. Use a quick manual run unless the Testing section asks for a test.

- All tests pass, and ruff is clean.
- On a temporary database, `today` and `log` work, and invalid or reused proof is rejected.
- Exporting, then importing twice, gives the same attempts and XP.
- Applying a changed plan keeps all history, and a broken plan is rejected safely.
- A one-day temporary phase starts today and the normal plan returns tomorrow. A weekly task appears only when due.
- Plans with no date, a tentative date, a fixed date and a past date all work.
- A plan for a non-coding goal works, with its own task types.
- Two separate data folders with different plans don't affect each other.
- A sample `devquest-results.json` imports correctly, and fake XP inside it is ignored.
- Progress checks keep their scores apart from XP, and `quest progress` handles no checks, one check and several.
- Levels stop at 50, a medal gate holds until a boss is passed, and saved XP then counts.
- A boss gives XP once, and its gaps appear as reviews.
- Day, week and month cards show the correct totals, and no private details appear in the image or caption.
- Messages don't repeat within 10 picks, and no animation runs with `--json` or `fun = false`.
- My own `~/.claude/settings.json` is unchanged after install, init and play.
- `install.py` can be run twice without problems.
- The README is clear and well organised, with setup steps for PowerShell, cmd and Linux.
- `CLAUDE.md` is under 60 lines.

## How to work

1. Show me the plan, folder structure and database schema first. Wait for my OK before writing code.
2. Build everything in this file properly. Don't cut, simplify or postpone a listed feature to save time, tokens or code. If something seems wrong or too hard, tell me and let me decide.
3. Don't add features that aren't listed. Put your own ideas in `IDEAS.md` instead.
4. Build in four phases. Each one must work fully before the next, so stop after each, show me how to try it, and wait for my OK.
   - **Phase 1:** the CLI, plans, game rules, `/quest-setup`, `/quest`, `/quest-duel`, `/quest-review` and `/quest-plan`.
   - **Phase 2:** the game feel, `/quest-boss`, `/quest-learn`, progress checks and the progress report.
   - **Phase 3:** the Claude chat skill, its import flow and the "Use it yourself" section.
   - **Phase 4:** share cards. Add Pillow here, not earlier.
5. Follow the Testing section. Don't add extra test runs or repeated checks.
6. When finished, tell me what you couldn't check on this operating system.

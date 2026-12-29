# DevQuest

A terminal learning game: a Python CLI (`quest`) owns all data and rules, and Claude Code skills do the teaching.

**Status:** read `docs/status.md` first. Don't start a phase until the user says so.

## Read only what the task needs

Read each listed file in full before working on that area. Don't work from memory or from a summary.

| Working on | Read |
|---|---|
| Any code | `docs/spec/build-rules.md`, `docs/design.md` |
| Stack, overall behaviour | `docs/spec/overview.md` |
| Commands | `docs/spec/cli.md` |
| Database, export, import | `docs/database.md` |
| Plans, templates, setup, starting topics | `docs/spec/plans.md` |
| XP, levels, medals, proof, streak, reviews | `docs/spec/game-rules.md` |
| Home screen, messages, animations, share cards | `docs/spec/game-feel.md` |
| Skills, chat skill | `docs/spec/skills.md` |
| Leaderboards, `server/`, the web pages | `docs/spec/leaderboard.md` |
| Progress check and `quest progress` | `docs/spec/progress.md` |
| Progress report (`quest report`) | `docs/spec/progress.md`, `docs/report-plan.md` |

At the start of a phase, read every file in `docs/spec/`.

## Which file wins

- `docs/spec/` is the spec. Edit it there when the spec changes.
- The approved decisions in `docs/design.md` and `docs/report-plan.md` add to the spec.

## Always

- Never put anyone's background, plan, name or local paths in code, skills, templates or the repo. Don't create a user's plan for them outside `/quest-setup`.
- Windows (PowerShell and cmd) and Linux must work equally well.
- LF line endings. Add `.gitattributes` (`* text=auto eol=lf`) before the first commit.
- Commit after each working part. Never push.
- Never call the Anthropic API or SDK, or ask for an API key. DevQuest's own screens drive the user's Claude Code with `claude -p`, only from `tutor.py` and `engine.py`, with API key variables removed.
- Don't cut or postpone a listed feature, and don't add unlisted ones (ideas go in `IDEAS.md`).
- Stop after each phase, show how to try it, and wait for OK.

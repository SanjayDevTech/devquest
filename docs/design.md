# Approved design

Approved 2026-12-28. This adds to `docs/spec/`.

## Core design

- **Attempts are the source of truth.** XP, level, streak and review dates are calculated from them by pure functions, so importing or changing a plan can't corrupt totals. The highest level reached is also stored, so it never drops.
- **Plans are saved as versions** with a start date. `plan.toml` is the editable copy, and edits take effect only through `quest plan apply`, so a broken edit breaks nothing.
- **`quest statusline` skips Typer and Rich** so it can stay under 300 ms.
- **`DEVQUEST_HOME` overrides the data folder**, for tests and separate setups.

## Folder structure

```text
devquest/
├─ pyproject.toml  install.py  README.md  CLAUDE.md  IDEAS.md
├─ .gitattributes  .gitignore
├─ src/devquest/
│  ├─ __main__.py     # entry point, fast path for statusline
│  ├─ cli.py          # Typer commands
│  ├─ home.py         # home screen and menu
│  ├─ stage.py        # the fullscreen display
│  ├─ paths.py  db.py
│  ├─ scheduling.py   # reviews and streak (pure)
│  ├─ rules.py        # XP, levels, medals, gates (pure)
│  ├─ plan.py         # load, check, diff, apply
│  ├─ today.py  proof.py  transfer.py  arena.py  ui.py
│  ├─ checks.py       # phase 2
│  ├─ attempts.py  cli_progress.py  messages.py  animate.py  statusline.py
│  ├─ report.py       # phase 2 (pure calculations)
│  ├─ board.py  cli_board.py  # optional leaderboards
│  ├─ share.py        # phase 4
│  └─ data/  messages.toml, templates/{interview-prep,blank}.toml
├─ server/ site/      # leaderboard backend (Worker, D1) and website (Pages)
├─ skills/  shared_rules.md, one source per skill
├─ build_skills.py   # shared rules + source = SKILL.md
├─ package_skill.py  # phase 3
└─ tests/            # about 40 tests, plus about 5 for the report
```

## Phases

| Phase | Contents |
|---|---|
| 1 | CLI (including export and import), plans, templates, game rules, menu, arena, `install.py`, skills `quest-setup`, `quest`, `quest-duel`, `quest-review`, `quest-plan`, and saving the report data |
| 2 | Messages, animations, spinner and status line, boss, learn, progress checks, progress report and `/quest-report` |
| 3 | Chat skill, results import, `quest prove`, "Use it yourself" |
| 4 | Share cards and Pillow |

## How unclear rules are read

- **Streak:** a forgiven day keeps the streak but doesn't add to it. A missed Sunday and Monday are both forgiven, since they fall in different ISO weeks.
- **Boss:** `pass` gives 150 XP. A finished boss with `partial` or `miss` gives 100.
- **Reviews:** review XP counts only when the item is actually due.
- **Reused proof:** a solution file is matched by its content. A test command is matched by the command, folder and current git state.

## Decisions

1. Concepts, duels and reviews earn XP whenever a summary is saved, even on partial or miss. LeetCode and build tasks earn only on a pass with proof.
2. Add `quest check save/skip/postpone`, `quest statusline` and `quest log --gap TOPIC`, which the features need but the command table didn't list.
3. Topics added by `/quest-learn` or `quest topic add` are stored in the database, not the plan file, so applying a new plan never archives them.
4. The arena settings pre-allow only read commands, because `quest log` can run any test command.
5. Spinner tips from the arena settings mix with Claude's built-in tips.
6. Private local files stay untracked and listed in `.gitignore`.

## Claude Code settings format

Checked on 2026-12-28 at https://code.claude.com/docs/en/settings-reference. Check again before writing the file.

- `spinnerVerbs`: `{"mode": "replace" | "append", "verbs": [...]}`
- `spinnerTipsOverride`: object with `tips`, `tipsFile`, `label`, `excludeDefault`. Project and local settings honour plain string tips only.
- `statusLine`: `{"type": "command", "command": "...", "padding": n}`, optional `refreshInterval` in seconds.

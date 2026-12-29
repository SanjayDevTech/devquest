## CLI commands

Read commands also support `--json`, for the skills to use.

| Command | What it does |
|---|---|
| `quest` | Opens the home screen: level, XP bar, streak, today's quests and a menu. |
| `quest init` | Creates the data folder and database, then tells the user to run `quest play`. Asks no plan questions; in a terminal it offers the optional LeetCode account check and MCP server once. `--template NAME` starts from a template without Claude. |
| `quest play` | Opens interactive Claude Code in the DevQuest arena folder, with `/quest-setup` if there is no plan yet, otherwise with `/quest`. If `claude` is missing, explains how to install it. If `ANTHROPIC_API_KEY` is set, warns that usage may be billed to the API and asks before continuing. |
| `quest plan show` / `quest plan path` | Shows the current plan, or where its file is. |
| `quest plan apply FILE` | Checks a changed plan, shows what will change, asks for confirmation, backs up the old plan, then applies it. `--yes` skips the question. |
| `quest today` | Shows today's tasks from the plan. By default: 1 LeetCode problem, 1 concept and 1 build task. Stays the same all day. Prefers weak topics. |
| `quest log` | Saves an attempt: topic, type, result (pass, partial, miss), hints used, minutes, notes and proof. |
| `quest due` | Lists the reviews due today. |
| `quest stats` | Shows streak, XP, level, weakest topics and days until the goal date, if there is one. |
| `quest progress` | Compares my progress checks over time. |
| `quest report` | Shows the progress report, described under Progress check (phase 2). |
| `quest topic add` / `quest topic list` | Manages topics. |
| `quest chat` | Claude Code's full abilities on DevQuest's own screen. |
| `quest play --classic` | Plays inside Claude Code. |
| `quest leetcode connect NAME` / `disconnect` / `status` | Turns the optional LeetCode account check on or off. `quest leetcode session` saves the optional cookie. |
| `quest export FILE` / `quest import FILE` | Moves my plan and progress between machines as JSON. Phase 3 adds `quest prove`, described below. |

- Long notes and summaries can be passed with `--notes-file`, pointing to a UTF-8 file.
- Give every attempt a UUID, so importing the same file twice never duplicates attempts or XP.

## CLI commands

Read commands also support `--json`, for the skills to use.

| Command | What it does |
|---|---|
| `quest` | The only command a user needs. Sets up on first run, then opens the game: level, XP bar, streak, today's quests and a menu, including chat. |
| `quest init` | Hidden from help; `quest` runs it on first use. Creates the data folder and database, then opens the game if there is no plan yet, or else tells the user to run `quest`. Asks no plan questions; in a terminal it offers the optional LeetCode account check and MCP server once. Leaderboards are offered when the plan is made. `--template NAME` starts from a template without Claude. |
| `quest play` | Same as `quest`. Hidden from help. |
| `quest plan` | Changes the plan in a conversation, or makes the first one. Chat's `/quest-plan` does the same. |
| `quest --version` (`-V`) | Prints the version. The home screen shows it under the title. |
| `quest screen [full\|plain]` | Shows or saves the display: fullscreen (the default) or plain. `DEVQUEST_SCREEN` overrides it for one run. Not exported. |
| `quest update [--check] [--auto on\|off]` | Installs the latest version from GitHub. On Windows it changes nothing while DevQuest is still open. The home screen shows a notice when there is one, checking at most once a day, and sends nothing about the user. |
| `quest plan show` / `quest plan path` | Shows the current plan, or where its file is. |
| `quest plan apply FILE` | Checks a changed plan, shows what will change, asks for confirmation, backs up the old plan, then applies it. `--yes` skips the question. |
| `quest today` | Shows today's tasks from the plan. By default: 1 LeetCode problem, 1 concept and 1 build task. Stays the same all day. Prefers weak topics. |
| `quest log` | Saves an attempt: topic, type, result (pass, partial, miss), hints used, minutes, notes and proof. |
| `quest note [TOPIC] [TEXT]` | Keeps the player's own notes on a topic as typed, or reads them; a new topic name adds a topic. Without a topic, lists topics with notes. No XP and no Claude. Saved as `notes/<topic>.md` in the data folder and included in export and import. `--notes-file` and `--json` work. The game menu has "My notes": a multiline editor (Ctrl+S or Esc then Enter saves) that adds to a topic's notes or edits them. `--edit` opens the same editor. The version before an edit goes to the backups folder. `--replace` takes the new text in place of the notes. Claude saves notes with this command when asked, in chat and in the skills. |
| `quest due` | Lists the reviews due today. |
| `quest doctor` | Checks Python, Claude Code and its sign-in, git, uv, npx, the skills, the arena settings, the database, the plan and the version, and says how to fix each. Changes nothing and sends nothing to Claude. Exits 1 when something the game needs is missing. |
| `quest stats` | Shows streak, XP, level, weakest topics and days until the goal date, if there is one. |
| `quest progress` | Compares my progress checks over time. |
| `quest report` | Shows the progress report, described under Progress check (phase 2). |
| `quest topic add` / `quest topic list` | Manages topics. |
| `quest nudge [on\|off]` | The optional reminder in Claude Code, described in `game-feel.md`. `quest nudge show` is what the hook runs. |
| `quest problems [blind75\|neetcode150\|own LINK…]` | Shows or chooses the problem list that comes first. The skills use it. |
| `quest share [--period day\|week\|month]` | Makes a share card, described in `game-feel.md`. `--learned` and `--name` are optional. |
| `quest undo [ID]` | Removes a saved attempt, the latest by default, with its proof and XP, after asking. `--list` shows the last 10 with ids, `--yes` skips the question. The game menu has "Undo last entry". |
| `quest chat [--light]` | Opens the chat directly; `--light` leaves out MCP servers. Hidden from help. In the chat, `/note [TOPIC]`, `/undo`, `/share`, `/board`, `/stats`, `/quest-plan` and `/game` are DevQuest's own: they run without Claude and don't clear the conversation (`/game` opens the game screen). |
| `quest play --classic` | Opens interactive Claude Code in the DevQuest arena folder, on `/quest-menu` or `/quest-setup`. Warns if `ANTHROPIC_API_KEY` is set and asks before continuing. |
| `quest leetcode connect NAME` / `disconnect` / `status` | Turns the optional LeetCode account check on or off. `quest leetcode session` saves the optional cookie. |
| `quest board` / `quest group` | The optional leaderboards, described in `leaderboard.md`. |
| `quest export FILE` / `quest import FILE` | Moves my plan and progress between machines as JSON. |
| `quest prove ATTEMPT_ID` | Adds proof to a passed code attempt that was saved without it, such as one from the chat skill, and gives its XP. |
| `quest check save --file FILE` / `skip` / `postpone [--days N]` | Saves a finished progress check, or puts it off. The skills use these. |

- While the game, the chat or plan changes are open, the terminal's title reads "DevQuest", where the terminal allows it, and the old title comes back on leaving.
- Long notes and summaries can be passed with `--notes-file`, pointing to a UTF-8 file.
- Give every attempt a UUID, so importing the same file twice never duplicates attempts or XP.

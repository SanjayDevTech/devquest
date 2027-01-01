# DevQuest

**[devquest-claude.pages.dev](https://devquest-claude.pages.dev/)**

A learning game in your terminal. It gives you daily tasks, interviews you, brings back what you got wrong and rewards real work.

The `quest` command keeps your data and applies the rules. Claude Code skills do the teaching. Your plan, progress and notes stay on your machine, and there is no API key. What you type goes to Claude through your own account. Otherwise, only the [leaderboards](#leaderboards-optional) and the [LeetCode account check](#leetcode-account-check-optional) send anything about you, and both are off unless you turn them on.

## You need

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/)
- git
- [Claude Code](https://code.claude.com/docs/en/setup), signed in with your own Claude plan

## Use it yourself

**Ask Claude.** In Claude Code, say:

```text
Install DevQuest from https://github.com/SanjayDevTech/devquest by following its INSTALL.md
```

**Or one command**, if you have Node.js 18 or newer and uv:

```text
npx github:SanjayDevTech/devquest
```

If PowerShell says running scripts is disabled, use `npx.cmd github:SanjayDevTech/devquest`.

Then run `quest`. That's the only command you need.

**Or by hand:**

```text
git clone https://github.com/SanjayDevTech/devquest devquest
cd devquest
uv run install.py
quest
```

The first run creates your data folder, then helps you make a plan: describe your goal or pick a template. Everything else is on the menu.

### First time on Windows (PowerShell)

```powershell
winget install --id Git.Git -e
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Open a new window, then run the four commands above.

### First time on Windows (cmd)

```bat
winget install --id Git.Git -e
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Open a new window, then run the four commands above.

### First time on macOS

Not tested: it was built without a Mac. With [Homebrew](https://brew.sh):

```sh
xcode-select --install        # git
brew install uv node
```

Open a new shell, then run the four commands above. Tell us what breaks in a GitHub issue.

### First time on Linux

```sh
sudo apt install git          # or your distribution's package manager
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Open a new shell, then run the four commands above.

If `quest` isn't found, run `uv tool update-shell` and open a new terminal. To update later, run `quest update`, or `git pull` and `uv run install.py` in your clone.

`install.py` installs the command and copies the skills to `~/.claude/skills`. It is safe to run twice and never overwrites a skill it didn't create. It doesn't change your Claude Code settings: DevQuest's spinner texts and status line live in an `arena` folder that `quest play --classic` uses. The one exception is the optional reminder below.

Want a nudge while you work on other things? `quest nudge on` adds a one-line reminder when you start or resume Claude Code, or `/clear`, once a day, while quests are left. `quest nudge off` removes it.

## DevQuest's own screen

`quest` runs the whole game on DevQuest's own fullscreen display, with Pip the mascot. Your signed-in Claude Code does the teaching through `claude -p`, so it uses your plan's limits, not API credits.

**Getting around.** Scroll with the mouse wheel or PgUp and PgDn; Ctrl+End jumps back to the newest line. Drag to select text and it is copied when you let go (drag to the top or bottom edge, or turn the wheel while holding, to select more than a screenful) (most terminals also let you select the usual way while holding Shift). Menus take arrows, the number or letter shown, or a click. Ctrl+C stops a reply or leaves an activity. When you leave, your terminal is as it was before.

If the fullscreen display doesn't suit your terminal, `quest screen plain` goes back to the plain one (`quest screen full` to return), and `DEVQUEST_SCREEN=plain` does it for one run.

**Ask Pip anything** on the menu gives you Claude Code's abilities on the same screen: reading and editing files, running commands, web search, MCP servers, skills and sessions. It asks before anything that needs permission, and asks once whether you trust the folder. Enter sends; for a new line press Shift+Enter (or Ctrl+J, which works in every terminal, including over SSH), in chat and in your answers during quests. Type `/` to see command suggestions (Tab picks one), or `/help` for the list. `/note`, `/undo`, `/share`, `/board`, `/stats`, `/quest-plan` and `/game` run in DevQuest itself, without Claude.

| Work | Model |
|---|---|
| Reviews, journal, report | Haiku |
| Quests, code review, progress check | Sonnet |
| Duel, boss, writing your plan | Opus (Sonnet once your week is 80% used) |
| Talking about your plan | Sonnet |
| Chat | Chosen per message. Up to Opus at once, back to Sonnet after three ordinary messages. `/model` overrides it |

Your MCP servers and connectors load into every chat and take up context. To leave them out, start the chat with `quest chat --light`.

Every reply shows the model, context use and your 5-hour and weekly limits. `DEVQUEST_MODEL=sonnet` forces one model.

Quests and duels show where to learn the topic: links from your own plan material and a few Pip searches for. They come back after a partial or miss, and **Resources** on the menu lets you reread and tick them off.

For coding problems you choose Blind 75, NeetCode 150 or your own set, described in your words or shared with `/attach`. Change it later under **Resources**.

A pattern that's new to you starts with a worked example. Once you've solved three of a pattern, DevQuest stops naming it, so you pick the approach yourself. Every second review of a problem is solving it again, and a pass counts as provisional until you repeat it days later.

Before a concept quest or duel you can get a study list: what to cover, with blogs and videos searched for at that moment. Dead links are dropped and lists are saved in the `study` folder of your data folder. Searching uses more of your plan than a normal reply.

Not in the chat: IDE integration, image pasting, rewinding, and Claude Code's settings and sign-in screens. Use `claude` for those, or play inside Claude Code with `quest play --classic`.

Anthropic's [rules](https://code.claude.com/docs/en/legal-and-compliance) tell developers building products on Claude Code's SDK to use API keys rather than route requests through people's plan logins. A shared app using `claude -p` may fall under that, and its billing could change.

While making or changing a plan, you can drag a file into your message along with what you want; DevQuest asks before attaching it. `/attach` shares a file, PDF or link, and `/apps` reads from a connected app such as Notion. Pip asks before reading and can't change anything there.

## Updates

The home screen tells you when a newer version is on GitHub. Run `quest update` to install it; your plan and progress stay. `quest update --check` only checks. DevQuest reads one public file from GitHub at most once a day and sends nothing about you; `quest update --auto off` or `DEVQUEST_NO_UPDATE_CHECK=1` stops it. Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## Commands

You only need `quest`. The rest are shortcuts, or are used by DevQuest and its skills.

| Command | What it does |
|---|---|
| `quest` | **The game. The only one you need.** |
| `quest plan` | Changes your plan in a conversation. In chat, type `/quest-plan`. |
| `quest init [--template NAME]` | Setup, which `quest` runs for you. Use it to start from a template without Claude. |
| `quest play --classic` | Plays inside Claude Code instead. It asks you to trust DevQuest's folder the first time. |
| `quest chat [--light]` | Opens the chat directly. |
| `quest screen [full\|plain]` | Chooses the fullscreen or plain display. |
| `quest hud` | The dashboard Claude Code shows when a session starts. |
| `quest today` / `quest due` / `quest stats` | Today's tasks, due reviews, your numbers. |
| `quest log --type T --result pass\|partial\|miss ...` | Saves an attempt. The skills do this for you. |
| `quest prove ATTEMPT_ID ...` | Adds proof to a pass saved without it. |
| `quest note [TOPIC] [TEXT]` | Keeps your own notes on a topic, or reads them. `--edit` changes saved notes. You can also just ask: in **Ask Pip anything**, Claude Code or the Claude app. Also "My notes" in the game menu, with a multiline editor. No XP. |
| `quest undo [ID]` | Removes an entry saved by mistake, with its XP. `--list` shows ids. Also in the game menu. |
| `quest doctor` | Says what is missing or out of date, and how to fix it. |
| `quest nudge [on\|off]` | The optional reminder in Claude Code. |
| `quest plan show` / `quest plan path` | Shows the plan, or where its file is. |
| `quest plan apply FILE [--yes] [--today]` | Checks a changed plan, shows the changes, applies it. |
| `quest topic add TITLE --area AREA` / `quest topic list` | Manages topics. |
| `quest problems blind75\|neetcode150` | Chooses the problem list that comes first. |
| `quest check save --file FILE` / `quest check skip` / `quest check postpone [--days N]` | Progress checks. |
| `quest progress` | Compares your progress checks. |
| `quest report --period week\|month\|all [--save FILE.md]` | Progress report. |
| `quest share --period day\|week\|month` | Makes a share card. |
| `quest export FILE` / `quest import FILE` | Moves your plan and progress. |

Commands that show data also accept `--json`. `quest COMMAND --help` lists every option.

## Skills in Claude Code

| Skill | What it does |
|---|---|
| `/quest-menu` | Home screen: stats, quests and an arrow-key menu. |
| `/quest-setup` | Makes your first plan. |
| `/quest` | Runs today's tasks one at a time. |
| `/quest-duel [topic]` | Mock design interview, scored out of 5. |
| `/quest-review` | Quizzes you on due items. |
| `/quest-boss` | 45-minute mock interview, no hints. |
| `/quest-learn` | Turns something you learned into a reviewed topic. |
| `/quest-check` | Progress test with no hints or teaching. |
| `/quest-report` | Explains your report and suggests one plan change. |
| `/quest-plan` | Changes your plan in plain words. |

## Game rules in brief

- **XP:** LeetCode 30 (15 with hints), concept 20, duel 40, boss 100 completed or 150 passed, build 40, review 10, something learned 15. Apart from bosses, at most 250 XP counts per day.
- **Proof:** LeetCode and build tasks earn XP only on a pass with a commit (`--commit HASH --repo FOLDER`), a passing test command (`--test "COMMAND" --dir FOLDER`) or a solution file (`--file PATH`). Other tasks need a saved summary. A commit must change files and be made no earlier than the day of the task. `/quest` reads your work before logging a pass. The same proof never counts twice.
- **Levels:** 50 of them. Level L needs `30 * (L - 1)^2` XP. Medals are Bronze (1-9), Silver (10-19), Gold (20-34), Platinum (35-49) and Diamond (50). Reaching 10, 20, 35 and 50 also needs a passed boss. Levels and medals never go down.
- **Reviews:** after a pass, the next review comes in 1, 3, 7, then 14 days. A miss starts again, a partial repeats the interval. A review earns XP only when it is due.
- **Streak:** any day with XP counts. One missed day per week is forgiven.

## LeetCode account check (optional)

`quest init` asks about this once; press Enter to skip. To turn it on later:

```text
quest leetcode connect YOUR_USERNAME
```

**LeetCode's terms of service forbid automated scraping and crawling, so your account could be restricted or banned.** DevQuest shows this warning and waits for your yes before it sends anything. While connected, a LeetCode pass counts only if LeetCode shows it accepted on the quest's day, so submit there first. With the cookie below saved, DevQuest checks your own submissions; without it, only your public recent list (the last 20, and empty for some accounts). With the cookie below saved, `quest` reads the code you submitted; otherwise you paste it or give a file. No password is used, and your username stays on this machine. It relies on an unofficial endpoint that may stop working; turn it off with `quest leetcode disconnect`.

You're also asked, separately, about [leetcode-mcp-server](https://github.com/jinzcdev/leetcode-mcp-server) (third party, needs Node.js 20+), so Claude can look up problems during play and, with your session cookie, read your submitted code. DevQuest tells you where to copy the cookie from and takes it as hidden input. Add or renew it any time, as cookies expire:

```text
quest leetcode session
```

**The cookie is your logged-in account.** It is saved as plain text in `leetcode.session` in your data folder, never exported, and sent only to LeetCode (to check your submissions) and to that server. `quest leetcode disconnect` deletes it.

## Plans

A plan is one TOML file: goal, optional goal date, daily tasks, topics and dated phases. Change it with `/quest-plan`, or edit the file and run:

```text
quest plan apply FILE
```

A change starts tomorrow unless you add `--today`. A broken file is rejected and the old plan keeps working. Removed topics are archived, never lost. You can apply a friend's plan file: it holds no progress. The format is described in [skills/plan_format.md](skills/plan_format.md).

## The Claude app (web, desktop, phone)

The `devquest` chat skill works with files, since the app can't reach `quest`.

1. Build it: `uv run package_skill.py`
2. Upload `dist/devquest.zip` in the Claude app's skills settings.
3. Run `quest export devquest-export.json` and attach that file to a chat. Without it you can still practise any topic.
4. At the end of the session, download `devquest-results.json` and run `quest import devquest-results.json`.
5. If the session changed your plan, run `quest plan apply plan.toml` on the file it gave you.

XP is calculated on your machine, not taken from the file. LeetCode and build passes from chat earn XP once you add proof, using the id that `quest import` prints:

```text
quest prove ATTEMPT_ID --file PATH
```

## Leaderboards (optional)

Compare weeks with friends. Off until you turn them on; you sign in with GitHub and DevQuest asks for no permissions.

```text
quest group create "Night owls"
quest group join CODE
quest board
```

| Command | What it does |
|---|---|
| `quest board [GROUP] [--last \| --all]` | Your groups' boards. |
| `quest board global [--last]` | The public board, also on the [website](https://devquest-claude.pages.dev/board.html). |
| `quest board private off` / `on` | Puts you on the public board, or takes you off. You start private. |
| `quest board preview` | Shows exactly what would be uploaded. |
| `quest board web` | Opens your own page, with everything the server holds. |
| `quest board off` | Stops this computer uploading. |
| `quest board delete` | Removes your account and its data. |
| `quest group` | Lists groups. Also `leave`, and for owners `code [--reset]`, `remove NAME` and `delete`. |

Also "Leaderboards" in the game menu and `/board` in the chat. Only dates, kinds and scrambled ids of attempts that earned XP are sent, never topics, notes, goals or your plan. See [privacy](https://devquest-claude.pages.dev/privacy.html). Scores are self-reported.

## Moving to another machine

```text
quest export devquest-export.json
```

On the other machine, after installing:

```text
quest import devquest-export.json
```

Importing the same file twice adds nothing twice. An export contains your notes and local proof paths, so keep it private.

## Share cards

```text
quest share --period week --learned "How consistent hashing works" --name "Your name"
```

This saves three PNGs in the `cards` folder inside your data folder, square (1:1), story (9:16) and wide (16:9), and prints a caption. `--learned` and `--name` are optional. In a terminal it then asks where to share it (LinkedIn, X, WhatsApp or elsewhere): it opens a post with the caption filled in and copies the picture for you to paste. Cards show only your streak, XP (with a chart by day), level and how far to the next one, medal, tasks and quests done, never your goal, weak topics, scores, notes or paths. DevQuest never posts anything.

## Make it yours

- **Messages:** edit `messages.toml` in your data folder.
- **Animations:** set `fun = false` in your plan, or set `NO_COLOR`.
- **Data folder:** `%LOCALAPPDATA%\devquest` on Windows, `~/Library/Application Support/devquest` on macOS, `~/.local/share/devquest` on Linux. Set `DEVQUEST_HOME` to use another, for a separate profile:

| Shell | Command |
|---|---|
| PowerShell | `$env:DEVQUEST_HOME = "D:\quest-data"` |
| cmd | `set DEVQUEST_HOME=D:\quest-data` |
| macOS, Linux | `export DEVQUEST_HOME=~/quest-data` |

## Uninstall

If you turned the reminder on, run `quest nudge off` first to take its hook out of your Claude Code settings. If you forget, the hook stays there but does nothing.

```text
uv tool uninstall devquest
```

Then delete the `quest`, `quest-setup`, `quest-duel`, `quest-review`, `quest-boss`, `quest-learn`, `quest-check`, `quest-report`, `quest-menu` and `quest-plan` folders in `~/.claude/skills`. Delete the data folder too if you want your progress gone.

## Development

```text
uv sync
uv run pytest
uv run ruff check .
uv run pyright
```

## Licence

[MIT](LICENSE). The bundled Poppins and Noto Sans fonts have their own licence, the SIL Open Font License, in `src/devquest/data/fonts/`.

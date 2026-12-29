## Game feel

It should feel alive and a little playful, like Claude Code, but never slow me down.

**In the CLI**
- Enter sends an answer or chat message. Shift+Enter adds a new line on every system, by asking the system whether Shift is held or reading the terminal's own signal. Ctrl+J and Esc then Enter do too, for SSH and Wayland-only terminals where Shift can't be seen.
- Each activity starts on an empty page with Pip as its header. Pip's art and the titles scroll away with the conversation. Pip's loading and verdict reactions stay where they happen.
- The game and chat take the whole screen, as Claude Code's fullscreen mode does, and give the terminal back as it was, with one goodbye line:
  - One header line (version, activity, level, streak), the scrolling page, the input or menu, and one footer line (model, context, limits and keys).
  - The mouse wheel, PgUp, PgDn and Ctrl+Home or End scroll the current page. New text follows unless scrolled up, and then "Jump to the latest" appears.
  - While Claude works, the loading bar lists the latest steps under it: searches, pages read, apps opened and writing the reply.
  - Dragging with the mouse selects text and copies it on release; a double click takes a word, a third click the line. Menus can also be clicked.
  - Menus scroll and take at most half the window. The big title shows on the home screen only when the window is tall.
  - Ctrl+C stops a chat reply, leaves an activity (also while Pip is thinking) or cancels a sign-in.
- `quest screen plain` or `DEVQUEST_SCREEN=plain` gives the plain display, which clears the window between screens. It is used by itself when `TERM=dumb`, when output isn't a terminal or when fullscreen can't start.
- The home screen menu uses arrow keys and Enter, and also accepts number keys. Esc or Ctrl+C always exits cleanly.
- Finishing a task fills the XP bar. Level-ups, new medals and 7, 30 and 100-day streaks each get their own short celebration.
- Keep animations under 1 second (level-ups under 2), and let any key skip them. Never add fake waiting time.
- Show a different greeting, loading text and short line of encouragement each time. Don't repeat any of the last 10.
- Match the moment: first quest of the day, a pass, a miss, a level-up, a return after missed days. After a miss or a break, be kind and never guilt-trip.

**Reminder in Claude Code**
- Off until the player turns it on (`quest nudge on`, the menu, or a game offer that works like the leaderboard one, one suggestion at a time). Turning it on says which file changes and asks.
- It is one `SessionStart` hook (a new session, a resumed one or `/clear`) in their own Claude Code settings, backed up first; turning it off removes only that hook. There is never more than one, and it checks that `quest` exists first, so after an uninstall it does nothing. A settings file that can't be read is never rewritten.
- One line, once a day, only while quests are left, shown to the player with `systemMessage` so Claude doesn't get it. Silent on any error, inside DevQuest, and with no network.

**In Claude Code**
- `quest init` creates an `arena` folder in the data folder, with its own `.claude/settings.json`. `quest play` starts Claude Code there, so my normal Claude Code settings never change, except for the reminder below when I turn it on.
- That file sets `spinnerVerbs` (at least 40 DevQuest loading texts), `spinnerTipsOverride` (short learning tips and encouragement) and `statusLine`. Check the current format in the official Claude Code settings docs before writing it.
- `statusLine` runs `quest statusline`, which prints one line: level, XP, streak and today's progress. It must finish in under 300 ms and never show an error.
- Skills announce wins in one short line, using the real numbers from the CLI.

- The arena also shows a dashboard when a session starts (`quest hud`), uses a DevQuest output style, and `quest log` prints text banners where animations can't play.

**Messages**
- The home screen ends with a rotating pro tip about DevQuest's own features, from the `protip` list. The `tip` list stays study advice for Claude Code's spinner.
- Keep all text in one editable `messages.toml`, with at least 20 lines per category. Friends can add their own.
- Write original lines. Don't use quotes from real people, films, games or songs.

**Turning it off**
- Turn animations off for `--json`, `NO_COLOR`, output that isn't a terminal, and when `fun = false` is in the plan.

## Share cards

`quest share --period day|week|month` makes an image in three shapes and a short caption that the user can post themselves. In a terminal it then asks where to share it (LinkedIn, X, WhatsApp or somewhere else): the picture is copied to the clipboard and a new post opens with the caption filled in, so the user pastes the picture and presses post. DevQuest itself posts nothing.

- The game offers the day's card when about 70% of today's quests are done (the user can finish first) and again at 100%. The art is drawn by the code, with Pip and all text in the image.
- The caption ends with where to get DevQuest, and the image shows the same address. The landing page is the static site in `site/`.
- Save PNGs of 1080 x 1080, 1080 x 1920 (story) and 1920 x 1080 (wide), and print the caption. Make it locally with Pillow and a bundled open-licence font. No online services.
- Show the streak, XP earned in the period, level, medal and number of tasks completed, laid out as tiles, with today's quests or the active days, progress to the next level and a chart of XP per day (7 days, 30 for a month). Use only real saved data.
- Use the medals from the level rules, with an original design.
- `--learned "TEXT"` adds one line about what the user learned.
- Private by default: never show the goal, goal date, companies, weak topics, scores, notes or file paths. Show a name only with `--name`.
- Never post, log in to or connect with a social media account.
- Print where the image was saved. If there is no activity in the period, say so instead of making an empty card.

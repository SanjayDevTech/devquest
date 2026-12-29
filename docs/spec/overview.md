# Build DevQuest

DevQuest is a terminal learning game. It gives daily tasks, interviews the learner, repeats what they got wrong, and rewards real work. Anyone must be able to install it and use it with their own plan. Each person has their own local data.

## How it works

- A Python CLI called `quest` owns all the data and rules.
- Claude Code skills do the teaching. They read and save only through the CLI and never touch the database directly.
- Goals, dates, topics and daily tasks live in an editable plan file, not in the code.
- Claude runs only through each person's own Claude subscription: interactive Claude Code, or the Claude app. Never call the Anthropic API or SDK, or ask for an API key.
- DevQuest's own screens (the game and its chat, both from `quest`) drive the user's Claude Code with `claude -p`, with API key variables removed. In game activities Claude has no tools, except web search and page reading when it looks for study lists, links or a problem set. In chat it has Claude Code's tools, MCP servers and skills, and DevQuest asks the user before anything that needs permission.
- Each job uses the cheapest model that does it well, and every reply shows the model, context use and the 5-hour and weekly limits.
- `quest play --classic` plays inside Claude Code instead.
- No web UI, accounts, cloud services or GitHub Actions. The one exception is the optional leaderboards (`leaderboard.md`): off until the user signs in, and the game never depends on them.

## Stack

Python 3.12+, uv, Typer, Rich, SQLite (stdlib `sqlite3`), platformdirs, questionary, pytest, ruff.

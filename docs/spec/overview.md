# Build DevQuest

DevQuest is a terminal learning game. It gives daily tasks, interviews the learner, repeats what they got wrong, and rewards real work. Anyone must be able to install it and use it with their own plan. Each person has their own local data.

## How it works

- A Python CLI called `quest` owns all the data and rules.
- Claude Code skills do the teaching. They read and save only through the CLI and never touch the database directly.
- Goals, dates, topics and daily tasks live in an editable plan file, not in the code.
- Claude runs only through each person's own Claude subscription: interactive Claude Code, or the Claude app. Never call the Anthropic API or SDK, or ask for an API key.
- One exception: the `quest app` prototype drives the user's own Claude Code with `claude -p`, with API key variables removed and all tools off.
- No web UI, accounts, cloud services or GitHub Actions.

## Stack

Python 3.12+, uv, Typer, Rich, SQLite (stdlib `sqlite3`), platformdirs, questionary, pytest, ruff.

# Installing DevQuest with Claude Code

Instructions for Claude, when the user asks you to install DevQuest from this repository.

1. Tell the user what will be installed: the `quest` command (with `uv tool install`) and DevQuest's skills in `~/.claude/skills`. Ask before going on.
2. Check `git --version` and `uv --version`. If one is missing, show the command that installs it and ask before running it.
   - Windows: `winget install --id Git.Git -e` and `winget install --id astral-sh.uv -e`
   - macOS (not tested): `xcode-select --install` for git, and `brew install uv`
   - Linux: the distribution's package manager for git, and https://docs.astral.sh/uv/getting-started/installation/ for uv
   A new terminal may be needed before a newly installed tool is found.
3. If this repository isn't on the machine yet, clone it into a folder the user chooses.
4. In the repository folder, run `uv run install.py`. It never overwrites a skill it didn't create. Report anything it skipped.
5. If `quest` isn't found afterwards, run `uv tool update-shell` and say that a new terminal is needed.
6. Ask the user to run `quest` themselves. On first run it sets up and asks optional questions that need their own answers, including accepting a risk to their LeetCode account. Don't run it, answer for them, or run `quest leetcode connect`.

Don't change the user's git or Claude Code settings.

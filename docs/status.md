# Status

## Done

All four phases are built, plus the optional LeetCode check, the MCP server question and the `npx` install. Automated tests and ruff pass on Windows.

Added since: DevQuest's own fullscreen screen, leaderboards, notes, resources and problem lists, the optional reminder in Claude Code, reading an accepted LeetCode submission, and (0.10.0) hints while solving, recording a quest you couldn't solve, and boss XP once a day. Changes are in `CHANGELOG.md`.

## Leaderboards (live)

See `docs/spec/leaderboard.md`. The tables were created and the Worker deployed on 2026-12-29, and a real GitHub sign-in works. When `server/` changes, deploy it (and apply any new migration) before pushing a release that needs it; a push alone updates only the website and installed copies.

Website: Part A is done, at https://devquest-claude.pages.dev/, deployed by each push to `main`. `vercel.json` only redirects the old Vercel address there, so the Vercel project stays.

## Not checked yet

- Leaderboards: a second real person joining a group, and the free-plan limits under use.
- macOS at all.
- 0.10.0's new choices by hand in a real terminal: a hint and "I couldn't solve it" while solving, trying a failed verdict again, and the duel area and problem list menus.
- The reminder line in an interactive Claude Code session or the desktop app, and its hook on Linux.
- Reading a real LeetCode submission with a real cookie, and pasting indented code in a real terminal.
- The fullscreen display by hand in a real terminal (Windows Terminal, cmd, a Linux desktop): how scrolling, drag to copy and pasting feel, and copying over SSH. It was checked in a simulated terminal on Windows and in tmux on Ubuntu under WSL, with a stand-in for Claude.
- Linux: on 2026-12-29 the tests, install and the commands that don't need Claude passed on Ubuntu under WSL. Not tried there: anything that talks to Claude, skipping an animation with a key, or a Linux desktop.
- Shift+Enter with a real key press, on any system. It can't be seen in a Wayland-only terminal or over SSH, where Ctrl+J is the way.
- A real `quest play` session with the skills, signed in.
- Asking Claude to follow `INSTALL.md`.
- The LeetCode account check against a real account, and the MCP server inside Claude Code.
- Uploading `dist/devquest.zip` to the Claude app.
- Skipping an animation with a key in a real Windows terminal.
- The built-in LeetCode links (the template's and `more_problems.toml`) haven't been opened on leetcode.com. On 2026-12-29 they were checked against a public list of problems, none paid-only.
- Opening a real post on LinkedIn, X or WhatsApp, and copying the card picture on macOS or Linux.
- The resources, problem list and own-set screens in a real terminal.

## Try it without touching real data

In PowerShell, from the repository:

```powershell
uv sync
$env:DEVQUEST_HOME = "$env:TEMP\dq-try"
uv run quest init --template interview-prep
uv run quest
uv run quest log --type concept --topic api-design --result pass --notes "Verbs and idempotency"
uv run quest report
uv run quest share --period week
```

In cmd use `set DEVQUEST_HOME=%TEMP%\dq-try`, in Linux `export DEVQUEST_HOME=/tmp/dq-try`.

`.gitattributes` keeps line endings LF even where Git converts them by default. Don't change global git settings.

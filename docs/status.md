# Status

## Done

All four phases are built, plus the optional LeetCode check, the MCP server question and the `npx` install. Automated tests and ruff pass on Windows.

## Leaderboards (in progress)

- Part A, moving the website from Vercel to Cloudflare Pages: `npm run site:deploy` in `server/` uploads `site/` to the Pages project `devquest-claude`. It is not deployed yet. The address in `README.md`, `site/index.html` and `share.py` changes once it is.
- Decided 2026-12-29: the website and leaderboard pages are on Pages (`pages.dev`); the backend is a separate Worker and D1 on `workers.dev`. The pages call it from another origin, so it needs CORS and a bearer token, not cookies.
- Part B, the leaderboards themselves: not started.

## Not checked yet

- macOS at all, and Linux, including skipping an animation with a key.
- A real `quest play` session with the skills, signed in.
- Asking Claude to follow `INSTALL.md`.
- The LeetCode account check against a real account, and the MCP server inside Claude Code.
- Uploading `dist/devquest.zip` to the Claude app.
- Skipping an animation with a key in a real Windows terminal.
- The LeetCode links in `interview-prep.toml` were written from memory, not opened.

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

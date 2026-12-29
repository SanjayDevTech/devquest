# Status

## Done

All four phases are built, plus the optional LeetCode check, the MCP server question and the `npx` install. Automated tests and ruff pass on Windows.

## Leaderboards (built, not live)

See `docs/spec/leaderboard.md`. Built and tried locally with a stand-in for GitHub; nothing is deployed or pushed. To go live, in this order:

1. In the GitHub OAuth app, tick "Enable Device Flow".
2. From `server/`: `npx wrangler d1 migrations apply devquest --remote`, then `npx wrangler deploy`.
3. Sign in for real with `quest board on`, make a group, and join it from a second GitHub account.
4. Push. The website and installed copies update from GitHub.

Website: Part A is done, at https://devquest-claude.pages.dev/, deployed by each push to `main`. `vercel.json` only redirects the old Vercel address there, so the Vercel project stays.

## Not checked yet

- Leaderboards: a real GitHub sign-in, the deployed Worker and its free-plan limits.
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

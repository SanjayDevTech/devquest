# Status

## Done

All four phases are built, plus the optional LeetCode check, the MCP server question and the `npx` install. Automated tests and ruff pass on Windows.

## Leaderboards (in progress)

- Part A, moving the website from Vercel to Cloudflare Pages: done, at https://devquest-claude.pages.dev/. The Pages project is connected to GitHub (output directory `site`, no build command), so a push to `main` updates the site. `npm run site:dev` in `server/` previews it. `vercel.json` only redirects the old Vercel address there, so the Vercel project stays.
- Decided 2026-12-29: the website and leaderboard pages are on Pages (`pages.dev`); the backend is a separate Worker and D1 on `workers.dev`. The pages call it from another origin, so it needs CORS and a bearer token, not cookies.
- Part B, the leaderboards themselves: not started. Wait for the user's "go", then build and test locally and stop before anything is deployed or pushed.
  - D1 database `devquest` (APAC) exists, id `4d83eb86-8328-47f9-8d6b-5b5e0d169823`. Its tables aren't created yet.
  - GitHub OAuth app client id (public, no secret needed): `Ov23liikJQTolf1WE8Zt`.
  - The backend Worker is named `devquest`, on `workers.dev`. Follow the plan approved in plan mode, as changed by the Pages decision above; `docs/leaderboard-plan.md` is an older local draft that the approved plan overrides.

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

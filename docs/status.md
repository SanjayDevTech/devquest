# Status (2026-12-29)

## Done

All four phases are built and committed. Nothing is pushed.

- The user asked for all phases to be built unattended, so there was no stop between phases.
- Automated tests and ruff pass on Windows.

## Not checked yet

- Linux, including skipping an animation with a key.
- A real `quest play` session with the skills, signed in.
- Uploading `dist/devquest.zip` to the Claude app.
- Skipping an animation with a key in a real Windows terminal.
- The LeetCode links in `interview-prep.toml` were written from memory, not opened.

## Try it

In a throwaway data folder (PowerShell):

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

For real use: `uv run install.py`, `quest init`, `quest play`.

## Environment seen on Windows

Python 3.12.10, uv 0.11.2, Claude Code 2.1.358. Global `core.autocrlf` is true, so `.gitattributes` is needed. Don't change global git settings.

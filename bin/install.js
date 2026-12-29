#!/usr/bin/env node
// Runs install.py through uv, so `npx` installs DevQuest on Windows and Linux alike.
"use strict";
const { spawnSync } = require("node:child_process");
const path = require("node:path");

const root = path.resolve(__dirname, "..");

if (spawnSync("uv", ["--version"], { stdio: "ignore" }).status !== 0) {
  console.error("DevQuest needs uv, which wasn't found on PATH. Install it, open a new terminal");
  console.error("and run this again:");
  console.error(
    process.platform === "win32"
      ? "  winget install --id astral-sh.uv -e"
      : "  see https://docs.astral.sh/uv/getting-started/installation/"
  );
  process.exit(1);
}

const done = spawnSync(
  "uv",
  ["run", "--no-project", "--python", ">=3.12", path.join(root, "install.py")],
  { cwd: root, stdio: "inherit" }
);
process.exit(done.status ?? 1);

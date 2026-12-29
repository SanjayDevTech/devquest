## Leaderboards

Optional boards for groups of friends, and one public board. Approved 2026-12-29. Cheating can't be prevented, because everything runs on the player's computer, so the server does the scoring, days are capped, boards are weekly, and players are told once when they turn it on, and on the public board page: **Please don't cheat. DevQuest is just for fun and learning.** It isn't repeated on every board. The CLI never shows the backend's address. No prizes; scores are self-reported.

| Board | Who can see it | Who is on it | Periods |
|---|---|---|---|
| Group | Its members only | Every member | This week, last week, all time |
| Global | Anyone, no sign-in | Only people who turned private off | This week, last week (top 100, and a username lookup) |

- **Off by default.** Opting in shows what is sent, then asks. Turning on, joining or changing a group, `private off`, `web`, `off` and `delete` need a real terminal and the player's own yes, so Claude can't do them.
- **Offered a few times:** at the end of setup, once a plan is made, and after an activity that leaves the player with XP, the game mentions leaderboards (default "Skip for now"), again a week or more later, three times in all, with "Don't ask again" each time. A signed-in player who is private is asked about the public board instead. The usual disclosure and yes/no questions still apply.
- **Private is on by default** and belongs to the account. Turning it off says that the GitHub username, active days and points become public. Joining a group doesn't change it, and private people still show to their own group.
- **Sign-in is from `quest` only**, with GitHub's device flow and no permissions. The server runs the flow, keeps GitHub's id and username and discards its token. DevQuest's token is kept in `<data>/board.token` with the address of the server that made it, is never exported, and Claude Code is denied reading it.
- **The website shows a person only their own data**, in full, plus the private switch. `quest board web` opens it with a link that works once, for 5 minutes; the session lasts until the tab closes, at most a day.
- **Opting out is per computer.** Other computers keep uploading, and uploaded data stays until `quest board delete`.
- **Ranking:** active days, then points. Ties share a rank.
- **Lookup:** the public board page finds public players by part of a username, so those below the top 100 see their place. At most 10 matches; private and banned players never match.

**Points:** leetcode 30, with hints 15, concept 20, duel 40, build 40, review 10, learned 15 (once a day), a plan's own types 20, boss passed 150 or finished 100 (one a day). Everything but the boss is capped at 250 a day. A plan's own XP values are ignored, so points can differ from `quest stats`.

**Dates:** a day is accepted up to 3 days late or 1 day ahead of the server's UTC date. Weeks are Monday to Sunday and settle on Thursday 00:00 UTC.

**Sent:** GitHub username, a random computer id, and for each recent attempt that earned XP: date, kind and an id scrambled with the account number. **Never sent:** topics, problems, notes, goals, companies, scores, plan, paths.

**Syncing:** after a `quest` command or a game activity, when what would be sent has changed. At most one try every 10 minutes, 3 seconds at most, silent. Never from `statusline`, `hud` or `leetcode mcp`. Opening a board uploads first. An upload replaces that computer's days in the accepted window, so an undo there lowers the board.

**Limits:** 50 members a group, 10 groups a user, 5 computers a user (a sixth signs out the one unused longest), 50 attempts a day, small requests, and rate limits on sign-in, upload, join, create and lookup, counted in D1. A group name is up to 30 letters, digits, spaces and hyphens, since Claude may read it. A removed member can't rejoin. When an owner leaves, the longest-standing member takes over; an empty group is deleted.

## Commands

- `quest board [GROUP] [--last | --all] [--json]`, `quest board global [--last]`
- `quest board on | off | preview | web | delete`, `quest board private [on | off]`
- `quest group` lists groups. `quest group create NAME | join CODE | leave [GROUP] | delete [GROUP] | code [GROUP] [--reset] | remove HANDLE [GROUP]`. A group is named or numbered; with only one, it can be left out.
- Game menu: "Leaderboards". Its heading names who is signed in, and "Log out on this computer" does what `quest board off` does. Chat: `/board`.

## Where it runs

- Website (`site/`): Cloudflare Pages, `https://devquest-claude.pages.dev`. `board.html`, `me.html`, `privacy.html`.
- Backend (`server/`): a Cloudflare Worker with a D1 database, `https://devquest.sanjay.workers.dev`. Another origin, so pages use a bearer token and CORS, not cookies.
- Scoring rules are all in `server/src/score.ts`; the tables are in `server/migrations/`.
- Deploy the backend before pushing a DevQuest release that uses it.

## Running it

From `server/` (Node 22.19 or newer). `npm test` runs the server tests against a local D1, and `npm run check` type-checks.

Locally: `npm run db:local`, `npm run dev` (backend on port 8787), `npm run site:dev` (website on 8788), then set `DEVQUEST_BOARD_URL=http://127.0.0.1:8787` and `DEVQUEST_SITE_URL=http://127.0.0.1:8788` for `quest`. Signing in still goes to GitHub.

Live:

```text
npx wrangler d1 migrations apply devquest --remote
npx wrangler deploy
```

To ban an account (it disappears from every board at once):

```text
npx wrangler d1 execute devquest --remote --command "UPDATE users SET banned = 1 WHERE handle = 'NAME'; DELETE FROM snapshots"
```

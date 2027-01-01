## Game rules

**Reviews**
- After each pass, the next review comes at 1, 3, 7, then 14 days by default. After the last interval, it stays there.
- A miss restarts at the first interval. A partial repeats the same interval.

**Learning**
- A problem in a pattern not yet tried offers a worked example first, on a different problem, which then leaves the screen.
- Once three problems of a pattern are passed, its name isn't shown before the answer.
- Every second review of a coding problem is solving it again from scratch; the player can choose to be asked instead.
- A pass is provisional until the topic is passed again at least 2 days later with no miss between. Until then the topic can't count as strong. XP and levels are unaffected.

**XP** (defaults, which a plan can change)

| Task | XP |
|---|---|
| LeetCode without hints | 30 |
| LeetCode with hints | 15 |
| Concept | 20 |
| Duel | 40 |
| Boss, completed | 100 |
| Boss, passed | 150 |
| Something learned | 15 |
| Build task | 40 |
| Review | 10 |

- A custom task type must use one of the proof types below, or a saved summary.
- LeetCode and build tasks need one of these as proof: a commit hash that exists in a given local repo, a test command that passes when the CLI runs it, or a solution file that exists.
- On `quest`'s own screen, code for a LeetCode problem can be pasted; it is saved in the data folder as the solution file.
- While solving a LeetCode or build quest the player can ask for a hint, the smallest first, or say they couldn't solve it. Hints are counted in the attempt. Giving up teaches the idea and approach without full code, and saves a miss, so it comes back as a review.
- With the account check on, a saved session cookie and the LeetCode MCP server, `quest` reads the code of the accepted submission through that server instead of asking for it, and asks only if that fails.
- Optional LeetCode account check, off until the user turns it on. On first use, warn that LeetCode's terms forbid scraping and the account could be banned, and get their own yes. While on, a pass on a LeetCode problem must appear accepted on LeetCode, dated on or after the day of the task. With a saved cookie for the same account, the check reads that account's own submissions of the problem; otherwise its public recent list, which is empty for some accounts.
- Optional LeetCode session cookie for the MCP server: only after its own warning and yes, typed by the user as hidden input. Kept in a file outside the database, never exported or written into Claude Code's files.
- A commit used as proof must change files and be made on or after the day of the task.
- Concepts, duels, bosses, reviews and things learned need a saved summary. A boss gives either the completed or the passed XP, not both. Boss XP counts once a day: a later boss the same day adds only what a better result is worth, and still counts for medal gates. Things learned earn XP once a day at most.
- The same proof can't earn XP twice.
- A plan can set 5 to 50 XP per task, but can't change boss XP or the level rules. Apart from bosses, at most 250 XP counts per day.

**Levels**
- There are exactly 50 levels. Everyone starts at level 1, and level 50 is the end.
- Total XP needed for level L is `30 * (L - 1)^2`. So level 2 needs 30 XP, level 10 needs 2,430, level 20 needs 10,830, level 35 needs 34,680 and level 50 needs 72,030.
- Medals: Bronze (1-9), Silver (10-19), Gold (20-34), Platinum (35-49), Diamond (50).
- **Medal gates:** moving up to levels 10, 20, 35 and 50 also needs a boss passed after reaching the level just before. XP earned while waiting is kept and counts as soon as the boss is passed. Gates start in phase 2, when bosses exist.
- Bosses get harder with each medal. The level 50 boss covers topics from the whole plan.
- Levels, XP and medals never go down, even after missed days or a plan change.
- The one exception is `quest undo`: a removed attempt takes its XP, level, reviews and ticked quest with it, and its proof can be used again. Progress checks are not touched.
- At level 50, show a special ending with the full journey: days active, problems solved, bosses passed and strongest topics. After that, XP and streaks still count, but there are no more levels and no reset.
- Keep the level rules in one place in the code and show the XP needed for the next level in `quest stats`.

**Streak**
- A day counts if I complete at least one task that earns XP.
- One missed day per ISO week is forgiven automatically.
- Use the computer's local date.

## Scheduling

Put all review-date and streak logic in `scheduling.py`, and implement it fully.

- Use pure functions with type hints and short docstrings. No database, terminal or system clock access: pass in today's date, the review intervals and the activity dates.
- Cover it with about 10 to 15 tests, including: a miss, a partial, the last interval, one and two missed days in a week, a missed Sunday followed by a missed Monday, a week that crosses New Year, and no activity yet.
- Today never breaks the streak while the day isn't over.

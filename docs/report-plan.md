# Progress report plan (approved, Phase 2)

The requirements are in `docs/spec/progress.md`.

- **Calculations:** `report.py` holds pure functions. Terminal, `--save` and `--json` output all come from the same result.
- **One feature:** `quest report` includes the progress check comparison, and `quest progress` shows only that part.
- **Periods:** `week` is the last 7 days against the 7 before, and `month` is 30 against 30.
- **`all`:** the first 30 days against the latest 30, and "not enough data yet" until there are 60 days of history.
- **Up, flat or down:** based on first-try results (pass 1, partial 0.5, miss 0). A change under 10 points is flat.
- **Weak to strong:** at least 5 attempts on the topic, with the first three under 50% and the last three at 80% or more.
- **Boss:** counts under boss scores, not under by-skill.
- **Summary:** built by the CLI from fixed sentence patterns.
- **Tests:** about 5, covering periods, first tries, the 5-attempt minimum, same-difficulty comparison and 7-day memory.

Expect the weekly by-skill view to often say "not enough data yet": three tasks a day over five areas is about four attempts each per week.

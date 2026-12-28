## Progress check

This shows whether DevQuest is really helping, not just whether I'm using it.

- `/quest-check` runs a baseline right after setup, then again after 7 days and every 30 days. It can be skipped or postponed.
- Each check uses new questions of similar difficulty on the same skills, chosen from the plan. No hints and no teaching until it ends.
- Save the full answers, a score for each skill using a fixed written rubric, and the time taken.
- `quest progress` compares the checks: what improved, what didn't, hints used per problem, and how much I remember after 7 or more days.
- Be honest. If there is no clear improvement, say so and suggest one change. Say when there is too little data to judge.
- Never mix these scores with XP or streaks.

### Progress report

This extends the progress check. It's one feature, not a second version: `quest report` includes the progress check comparison, and `quest progress` shows only that part.

**Phase 1: save the data**

Every attempt saves: date, topic, skill area, activity type (LeetCode, concept, duel, build, review, boss, learned), result, hints used, minutes, difficulty, score if there is one, and whether it was the first try or a repeat. Show me any database change before you make it.

**Phase 2: the report**

`quest report --period week|month|all` shows, in the terminal:

1. **Summary:** 3 plain sentences on what improved, what didn't, and what to do next.
2. **By skill** (LeetCode, backend, HLD, LLD, AI agents, or the areas in my plan): now compared with the previous period, with an up, flat or down mark.
3. **How I'm improving:**
   - problems solved without hints
   - average hints and minutes, compared only at the same difficulty
   - topics still remembered after 7 or more days
   - duel and boss scores over time
   - weak topics that became strong
4. **By activity:** time spent on each type, and how often its topics were remembered in later reviews.
5. **Consistency:** active days, streak and total time.

Also add:

- `--save FILE.md` to export the report, and `--json`.
- A `/quest-report` skill that explains the report, asks me one question about it, and suggests one change to my plan. It changes the plan only after I say yes.

Rules:

- The CLI calculates every number. The skill only explains them.
- Judge improvement by results, never by XP, level or streak.
- Count first tries separately from repeats.
- With fewer than 5 attempts in a group, say "not enough data yet".
- In the activity section, say "linked with", not "caused by".
- If I'm not improving, say so clearly and kindly.
- Tests: only for the calculations, about 5. Run them once at the end.

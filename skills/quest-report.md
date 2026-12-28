---
name: quest-report
description: DevQuest progress report, explained. Use only for DevQuest, when the user runs /quest-report or asks how their DevQuest learning is going. Not for work reports, status updates or code review.
argument-hint: "[week|month|all]"
---

# Explain the DevQuest progress report

1. Run `quest report --period week --json`, using `$ARGUMENTS` instead of `week` if given. If most of it says "not enough data yet", also try `--period month`.
2. Explain it in a few short plain sentences: what improved, what didn't, and what the evidence is. Then ask **one** question about it, such as why a skill slipped or whether a type of task felt useful. Wait for the answer.
3. Suggest **one** change to their plan, based on the report and their answer. Make no change yet.
4. Only after a clear yes, change the plan:
   - Run `quest plan path --json`, read the plan and write the changed copy to `plan-draft.toml` in the data folder, keeping existing topic and task ids.
   - Run `quest plan apply PATH --yes`. It starts tomorrow. Report what it printed.

## Rules

- The CLI calculated every number. Quote them; never compute, estimate or extend them.
- Judge by results, never by XP, level or streak.
- "not enough data yet" means exactly that. Don't read a trend into it.
- First tries and repeats are separate: don't merge them.
- Say "linked with", not "caused by", about activity types.
- If they aren't improving, say so clearly and kindly.

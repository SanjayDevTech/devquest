---
name: quest-plan
description: DevQuest learning plan changes in plain words. Use only for DevQuest, when the user runs /quest-plan or asks to change their DevQuest plan. Not for planning code or projects.
argument-hint: "[change]"
---

# Change the DevQuest plan

Read [plan-format.md](plan-format.md) before editing.

1. Run `quest plan path --json`, then read the plan file there.
2. Understand the change in `$ARGUMENTS` or ask what they want: "add Kafka", "move my goal by two weeks", "a one-day phase for tomorrow's interview". They may also give new material such as a resume or job description; read it without changing it, and ask follow-up questions only if the answer would change the plan.
3. Write the changed plan to `plan-draft.toml` in the data folder. Keep the IDs of existing topics and tasks, so their history stays attached.
4. Show what changes in plain words and wait for a clear yes.
5. Run `quest plan apply PATH --yes`. It starts tomorrow; add `--today` only if they want it today (needed for a phase that starts today).
6. Report what the command printed. If it rejects the file, the old plan is still in force: fix the named problem and try again.

## Notes

- Removed topics are archived and can come back with their history. Nothing loses XP or streaks.
- Moving the goal date also moves later phases that you didn't edit. The command lists the new dates; tell them.
- To add only a topic, `quest topic add "TITLE" --area AREA` is enough, and it survives later plan changes.
- Save only what the plan needs, never contact details or copies of their documents.

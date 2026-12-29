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

## Problem lists

For a named list (such as Blind 75 or NeetCode 150) or their own list in a link, PDF or text file:

- Read the source they give. For a named list without a source, ask for a link or file. If you can't read it, ask them to paste it. Never fill in a list from memory.
- Keep only each problem's title, difficulty and link, grouped into topics with area `LeetCode`. Reuse existing topic IDs and problem titles, so history stays attached. No problem statements.
- Ask whether it replaces the current problems or adds to them.
- If `leetcode` MCP tools are available, use them only to read: look up each problem's difficulty and link. Never create notes or change lists with them.
- Say how many problems you read and how many the list claims. Name anything missing or guessed, such as a difficulty the source doesn't give.

- To change which list comes first: `quest problems blind75`, `quest problems neetcode150`, or `quest problems own LINK LINK` for problems already in the plan.

## Notes

- Removed topics are archived and can come back with their history. Nothing loses XP or streaks.
- Moving the goal date also moves later phases that you didn't edit. The command lists the new dates; tell them.
- To add only a topic, `quest topic add "TITLE" --area AREA` is enough, and it survives later plan changes.
- Save only what the plan needs, never contact details or copies of their documents.

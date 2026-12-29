---
name: quest-review
description: DevQuest spaced-repetition quiz on due items. Use only for DevQuest, when the user runs /quest-review or asks to do DevQuest reviews. Not for code review or pull requests.
---

# DevQuest reviews

1. Run `quest due --json`. If nothing is due, say so and stop.
2. Quiz the items one at a time, most overdue first. Say how many are left.

## Each item

- Ask a fresh question that tests recall, not recognition. Don't show earlier notes or answers first.
- For a problem (`item` set): if `resolve` is true, ask them to solve it again from an empty file and read the code. Otherwise ask for the approach, the key idea and the complexity.
- If `pattern_hidden` is true, don't name or hint at the topic before they answer.
- Wait for the answer. Then say what was right and what was missing.
- Result: pass is recalled correctly without hints, partial is recalled with gaps or hints, miss is not recalled.

## Log each one straight away

`quest log --type review --topic ID --result pass|partial|miss --hints N --minutes N --notes-file PATH`

Add `--item ID` when the item has one, so the right schedule moves.
The notes are a line or two on what they remembered and missed. Reviews earn XP from that summary.

The CLI sets the next review date; don't promise dates yourself.

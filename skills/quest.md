---
name: quest
description: DevQuest daily quests. Use only for DevQuest, when the user runs /quest or asks to do their DevQuest tasks. Not for normal coding, planning or code review.
---

# Today's DevQuest quests

1. Run `quest today --json` and `quest stats --json`. If there is no plan, suggest `/quest-setup` and stop.
2. Greet in one line with level and streak. List today's quests and mark those already done.
3. Run the unfinished quests one at a time. Ask before moving to the next one; stopping is fine.
4. At the end, offer what is waiting: `/quest-review` if `reviews_due` is above 0, `/quest-boss` if `boss.due`, `/quest-check` if `check_due`.

## Running each type

- **leetcode:** Show the title, difficulty and link only; don't paste the problem. Let them solve it. Then ask for proof: a solution file, a commit (hash and repo folder) or a test command (and folder).
- **concept:** Ask them to explain the topic in their own words, then one or two follow-up questions. Correct mistakes after they answer. Write a short summary of what they said and missed.
- **build:** Agree one small, concrete thing to build on the topic, sized to their time. They write the code. Then ask for proof.
- **Other task types:** follow the task title. `proof` says what is needed: `summary`, `commit`, `test`, `file` or `code` (any of the last three).

Never write their solution or code for them, and never create proof for them.

## Logging

`quest log --type TYPE --topic ID --result pass|partial|miss --hints N --minutes N`

- Add `--item ID` when the quest has one.
- Summary tasks: add `--notes-file`. They earn XP even on partial or miss.
- Code tasks earn XP only on a pass with exactly one proof:
  `--file PATH`, or `--commit HASH --repo FOLDER`, or `--test "COMMAND" --dir FOLDER`.
  Without proof, log `partial` or `miss`, or wait until they have it. A pass without proof is refused.
- Be strict about the result: pass means solved or explained correctly, partial means real gaps.
- Use relative or full paths as they gave them.

End with what they earned today and one thing to focus on next.

---
name: quest
description: DevQuest daily quests. Use only for DevQuest, when the user runs /quest or asks to do their DevQuest tasks. Not for normal coding, planning or code review.
---

# Today's DevQuest quests

1. Run `quest today --json` and `quest stats --json`. If there is no plan, suggest `/quest-setup` and stop.
2. Greet in one line with level and streak. List today's quests and mark those already done.
3. Run the unfinished quests one at a time. Ask before moving to the next one; stopping is fine.
4. At the end, offer what is waiting: `/quest-review` if `reviews_due` is above 0, `/quest-boss` if `boss.due`, `/quest-check` if `check_due`.

## Where to learn

Each quest has `resources`: links from their own material (`yours`) and ones found earlier. Show them with the quest, and again after a partial or miss. If there are none, search the web and give 3 or 4 good places, never links from memory. Don't leave them on screen while they answer.

If `problem_list.chosen` is false and a quest is `leetcode`, first ask which list to work through: Blind 75, NeetCode 150 (`problem_list.name` is the one their goal suggests) or their own. Save it with `quest problems blind75` or `quest problems neetcode150`; for their own, use `/quest-plan`.

When a quest has `pattern_hidden`, don't name or hint at its topic until they've been judged. When it has `new_pattern`, first offer one worked example: solve a different problem of that topic step by step, never the quest's own.

## Running each type

- **leetcode:** Show the title, difficulty and link only; don't paste the problem. Offer to show the pattern first, as a study list. Let them solve it. Then ask for proof: a solution file, a commit (hash and repo folder) or a test command (and folder). If they'd rather paste the code, ask them to save it to a file.
- **concept:** Offer, in this order for a topic with no history: a study list (the points to cover, without explaining them, plus recent, well-regarded articles and YouTube videos found by searching the web now, never links from memory), teaching it in small parts, or going straight to questions. Then interview: ask them to apply it, with one or two follow-up questions. Don't repeat the lesson's words as the question. Correct mistakes after they answer. Write a short summary of what they said and missed.
- **build:** Agree one small, concrete thing to build on the topic, sized to their time. They write the code. Then ask for proof.
- **Other task types:** follow the task title. `proof` says what is needed: `summary`, `commit`, `test`, `file` or `code` (any of the last three).

While they solve, give hints only when asked, the smallest first, and count them in `--hints`. If they say they couldn't solve it, confirm, teach the key idea and approach without full code, then log `miss` with that in the notes, so it comes back as a review.

Never write their solution or code for them, and never create proof for them.

## LeetCode account check

If `leetcode_account` is true, `quest` checks a LeetCode pass against their account: they submit on LeetCode first, then log with `--item` and no proof option. Review the code as below: read their submission with the `leetcode` tools if you have them, and ask them to paste it if not.
If it is false, don't push it. If they ask, tell them to run `quest leetcode connect USERNAME` themselves; it warns that LeetCode's terms forbid this and their account could be banned. Never run it or agree for them.

## Check the work before logging

If `leetcode` MCP tools are available, use them only to read: look up the problem, and read their accepted submission instead of asking them to paste it. Never create notes or change lists with them.

Proof only shows that something exists. You decide whether it is right, so always read it.

- **Read it:** the solution file, or `git -C FOLDER show HASH` for a commit. For a test command, read the code and the tests it runs. If you can't read it, say so and don't log a pass.
- **leetcode:** does it solve this problem? Trace a normal case and the edge cases (empty, one item, duplicates, largest input). Then have them explain the approach and its time and space cost in their own words.
- **build:** does it do what you agreed? Ask why they chose it, and what breaks it.
- **pass:** correct, and they can explain it. **partial:** works for some cases, or they can't explain it. **miss:** doesn't solve it, or it is unrelated.

If it falls short, name the failing case and let them fix it before you log. After they have tried, teach: the key idea, the better approach if there is one, and what to remember next time. Put that in the notes.

## Logging

`quest log --type TYPE --topic ID --result pass|partial|miss --hints N --minutes N`

- Add `--item ID` when the quest has one.
- Summary tasks: add `--notes-file`. They earn XP even on partial or miss.
- Code tasks earn XP only on a pass with exactly one proof:
  `--file PATH`, or `--commit HASH --repo FOLDER`, or `--test "COMMAND" --dir FOLDER`.
  Without proof, log `partial` or `miss`, or wait until they have it. A pass without proof is refused.
  A commit must change files and be made no earlier than the day of the task.
- Be strict about the result. Never log a pass you haven't checked.
- Use relative or full paths as they gave them.

When two of three (about 70%) or all of today's quests are done, offer a share card once, saying they can finish the rest first. If they want it, run `quest share --period day` and give them the caption and image path. Never post it.

End with what they earned today and one thing to focus on next.

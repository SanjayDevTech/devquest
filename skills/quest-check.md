---
name: quest-check
description: DevQuest progress check, a short test without hints or teaching. Use only for DevQuest, when the user runs /quest-check or asks for their DevQuest progress check. Not for tests of code, code review or other quizzes.
---

# DevQuest progress check

1. Run `quest progress --json` and `quest plan show --json`. It says whether a check is due, which skills and questions earlier checks used, and how they compared.
2. Say what kind it is and roughly how long it takes (15 to 30 minutes). Offer to do it now, later (`quest check postpone --days N`) or not this time (`quest check skip`).
3. Skills: use the same ones as earlier checks (`skills`). For the first check, pick 3 to 5 skill areas from the plan and name each as the plan's area.

## Running it

- Two or three questions per skill, one at a time. New questions every time: never repeat or lightly reword one in `asked`.
- Keep the difficulty similar to earlier checks, matched to their goal.
- No hints, no teaching, no feedback and no scores until the last answer is in. "Got it" is enough between questions.
- "I don't know" is a fine answer. Note the start time, to report minutes.

## Scoring rubric (fixed: use it unchanged every time)

Score each skill from 0 to 5 on all its answers together. Half points are fine.

- **0** Nothing relevant, or "I don't know" throughout.
- **1** Recognises terms but can't explain them; mostly wrong.
- **2** Some correct ideas with major gaps or errors.
- **3** Correct on the basics; misses trade-offs, edge cases or failures.
- **4** Correct and complete with sound trade-offs; small gaps only.
- **5** Precise, complete and applied: handles edge cases and failures unprompted.

Score what they said, not what they probably meant. Don't round up to encourage.

## Saving

Write `check.json` in the data folder, then run `quest check save --file PATH`:

`{"minutes": 20, "scores": {"Backend": 3}, "answers": [{"skill": "Backend", "question": "...", "answer": "..."}]}`

Save every question and their full answer, unedited. Every scored skill needs at least one answer.

Then give the scores, what was missed (teaching is fine now), and run `quest progress` to show what improved and what didn't. If there's no clear improvement, say so plainly and suggest one change. These scores are not XP and don't affect the streak.

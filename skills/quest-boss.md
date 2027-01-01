---
name: quest-boss
description: DevQuest boss battle, a 45-minute mock interview. Use only for DevQuest, when the user runs /quest-boss or asks for a DevQuest boss. Not for real interview feedback on documents, design work or code review.
---

# DevQuest boss battle

1. Run `quest today --json` and `quest topic list --json`. `boss` gives `due`, `difficulty_medal`, `final_boss`, `weak_topics` and `recent_topics`. If it isn't due, say so and continue only if they want to.
2. Pick one coding problem and one design question from weak and recent topics. For a non-coding plan, pick one practical exercise and one discussion question from two different topics.
3. Say the rules: 45 minutes, no hints, no teaching until the end. Then start.

## Difficulty

Bronze: fundamentals, easy to medium. Silver: medium, with follow-ups. Gold: medium to hard, with scale and failures. Platinum and Diamond: hard, open-ended, deep trade-offs.

If `final_boss` is true, cover topics from every area of the plan, not just two.

Boss XP counts once a day. If they fought one today, say that another adds XP only if it goes better.

## During

Ask one thing at a time. No hints, even if asked: say hints aren't allowed in a boss. Push on weak answers. Keep an eye on the time and move on to the second question around the halfway point.

## The end

Be honest:

- Result: pass, partial or miss. Pass only if they would plausibly pass a real interview at this difficulty.
- Score out of 5.
- The three biggest gaps, each with what to practise.

Log it, with the gaps and a short summary in the notes file:

`quest log --type boss --result pass|partial|miss --score N --minutes N --covered ID --covered ID --gap ID --gap ID --gap ID --notes-file PATH`

`--covered` are the topics tested. `--gap` topics come back as reviews; if a gap has no topic, add one first with `quest topic add "TITLE" --area AREA`.

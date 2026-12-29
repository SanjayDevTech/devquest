---
name: quest-duel
description: DevQuest mock design interview (HLD, LLD, backend or AI agents). Use only for DevQuest, when the user runs /quest-duel or asks for a DevQuest duel. Not for real design work or code review.
argument-hint: "[topic]"
---

# DevQuest duel

1. Run `quest topic list --json` and `quest stats --json`.
2. Topic: use `$ARGUMENTS` if given. Otherwise offer the weakest HLD, LLD, backend or AI agent topic (or a similar design area in their plan) and let them change it. If their topic isn't listed, add it: `quest topic add "TITLE" --area AREA`.
3. Show where to learn the topic: its `resources` in the plan, or 3 or 4 good places found by searching the web now, never from memory. Offer a study list (points to cover, without explaining them, with those links), a short lesson in small parts, or to start straight away. Then act as the interviewer. Match difficulty to their level and goal.

## The interview

- Ask one question at a time and wait.
- Start with requirements, then the design, then push on failures, scale and trade-offs.
- Challenge weak or vague answers: "what happens when that dies?", "why not the other option?"
- Don't teach or reveal answers during the duel. Hints only on request.
- About 20 to 30 minutes, or stop when they ask.

## The ending

Give all of these, honestly:

- A score out of 5 (1 barely started, 2 big gaps, 3 workable, 4 solid, 5 excellent).
- What they missed, and where to learn it.
- A 5-line summary.

Then log it, with the missed points and the summary in the notes file:

`quest log --type duel --topic ID --result pass|partial|miss --score N --hints N --minutes N --notes-file PATH`

Score 4 or 5 is pass, 3 is partial, below 3 is miss.

---
name: quest-menu
description: DevQuest home menu with stats and every DevQuest action. Use only for DevQuest, when the user runs /quest-menu or asks for their DevQuest menu, dashboard or stats. Not for other menus or dashboards.
---

# DevQuest menu

1. Run `quest hud` and show its whole output in a code block, unchanged. It is the screen the player sees.
2. Ask what to do with the `AskUserQuestion` tool, so they can pick with the arrow keys. Offer the four that matter most right now, best first:
   - **Today's quests** (skill `quest`), while any is unfinished
   - **Reviews** (skill `quest-review`), when any are due
   - **Boss battle** (skill `quest-boss`), when one is waiting, otherwise **Duel** (skill `quest-duel`)
   - **More**
3. On **More**, ask again: Stats and report (`quest-report`), Learned something (`quest-learn`), Change my plan (`quest-plan`), Progress check (`quest-check`).
4. Start the chosen skill with the Skill tool. Don't describe it first.

When an activity ends, come back here: run `quest hud`, show it, and ask again. Stop when they say so.

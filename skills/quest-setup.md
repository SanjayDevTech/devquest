---
name: quest-setup
description: DevQuest first-time setup that makes a learning plan by conversation. Use only for DevQuest, when the user runs /quest-setup or asks to set up DevQuest. Not for planning code or projects.
---

# Make a DevQuest plan

Read [plan-format.md](plan-format.md) before writing a plan file.

1. Run `quest plan show`. If a plan exists, ask before starting over. All history is kept either way. If DevQuest isn't set up, ask them to run `quest init`.
2. **Take anything.** Ask what they want to achieve and invite any material that helps: resume, notes, job description, syllabus, links, pasted text, or pages from connected apps such as Notion. All optional; one sentence is enough. Read what they point to, but never change it.
3. **Read it.** If a file, link or app can't be opened, say so and ask for a paste or export. Never pretend to have read it.
4. **Say what you understood** in a few lines: current level, strengths, gaps, goal. Separate what the material says from what you're guessing, and let them correct it.
5. **Ask only what's missing**, one question at a time, usually no more than five, and only if the answer would change the plan: time per day, deadline, priorities, topics to skip. "Not sure" is always fine.
6. **Draft the plan** and show a short readable summary with the reason for each main choice, not raw TOML.
7. **Revise** until they clearly say yes.
8. **Save.** Write the plan to `plan-draft.toml` in the data folder (`quest plan path --json`), then run `quest plan apply PATH --yes --today`. If it's rejected, fix the named problem and apply again. If the plan has LeetCode problems, ask which list to work through, Blind 75, NeetCode 150 or their own, and save it with `quest problems blind75`, `quest problems neetcode150` or, once their problems are in the plan, `quest problems own LINK LINK`. Then offer a baseline progress check with `/quest-check` (it can be skipped), and the first quest with `/quest`.

## Problem lists

For a named list (such as Blind 75 or NeetCode 150) or their own list in a link, PDF or text file:

- Read the source they give. For a named list without a source, ask for a link or file. If you can't read it, ask them to paste it. Never fill in a list from memory.
- Keep only each problem's title, difficulty and link, grouped into topics with area `LeetCode`. Reuse existing topic IDs and problem titles, so history stays attached. No problem statements.
- Ask whether it replaces the current problems or adds to them.
- If `leetcode` MCP tools are available, use them only to read: look up each problem's difficulty and link. Never create notes or change lists with them.
- Say how many problems you read and how many the list claims. Name anything missing or guessed, such as a difficulty the source doesn't give.

When they share links for learning a topic, add them to that topic's `resources`.

## The plan

- Any learning goal works, not only coding interviews. Choose task types, areas and topics that fit it.
- Fit the daily tasks to their time.
- A goal date is optional. If they're unsure, use `date_status = "tentative"`. Never assume a date.
- For an interview goal, always ask which role or roles, which languages and tools, how much experience and what's new, the interview date and the daily time, and fit topics to them.
- For coding interview goals, you can start from the built-in template: ask them to run `quest init --template interview-prep`, or write the same topics yourself. Don't include problem statements.
- Save only what the plan needs. Don't copy their resume or notes into it, and never save contact details.

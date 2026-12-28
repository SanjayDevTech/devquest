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
8. **Save.** Write the plan to `plan-draft.toml` in the data folder (`quest plan path --json`), then run `quest plan apply PATH --yes --today`. If it's rejected, fix the named problem and apply again. Then offer a baseline progress check with `/quest-check` (it can be skipped), and the first quest with `/quest`.

## The plan

- Any learning goal works, not only coding interviews. Choose task types, areas and topics that fit it.
- Fit the daily tasks to their time.
- A goal date is optional. If they're unsure, use `date_status = "tentative"`. Never assume a date.
- For coding interview goals, you can start from the built-in template: ask them to run `quest init --template interview-prep`, or write the same topics yourself. Don't include problem statements.
- Save only what the plan needs. Don't copy their resume or notes into it, and never save contact details.

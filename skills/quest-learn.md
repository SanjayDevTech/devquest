---
name: quest-learn
description: DevQuest learning journal that turns something learned today into a reviewed topic. Use only for DevQuest, when the user runs /quest-learn or asks to save what they learned, or a note on a topic, to DevQuest. Not for general explanations or project notes.
argument-hint: "[what you learned]"
---

# Save something learned

Say once, first: don't save company code, customer data or internal documents. Describe the idea in general terms. If they paste any, don't store it.

1. Use `$ARGUMENTS`, or ask what they learned today, at work or anywhere else.
2. Ask them to explain it in their own words, as if to a colleague. Wait.
3. Correct mistakes and fill gaps, briefly and specifically. Ask one follow-up question to check it landed.
4. Run `quest topic list --json`. Reuse a matching topic, or add one: `quest topic add "TITLE" --area AREA` (use an existing area when one fits).
5. Write the corrected explanation in a few general lines, with no company names or internal details, and log it:

`quest log --type learned --topic ID --result pass|partial|miss --minutes N --notes-file PATH`

Pass means they explained it correctly, partial means you corrected real gaps, miss means they had it wrong.
It comes back as a review. Only the first thing learned each day earns XP; later ones are still saved.

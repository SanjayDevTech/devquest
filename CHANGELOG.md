# Changelog

## 0.10.2 (2027-01-01)

- Fixed: the game crashed after finding your accepted LeetCode submission, before reading its code.
- Fixed: sharing a card with "Somewhere else" crashed the game.
- Fixed: updating on Windows while DevQuest was open could leave `quest` unable to start. The installer now stops first and asks you to close it.

## 0.10.1 (2027-01-01)

- Fixed: an accepted LeetCode submission wasn't found when your public list of submissions is empty. With your cookie saved, `quest` now checks your own submissions.
- The terminal's tab is titled "DevQuest" while it's open.

## 0.10.0 (2027-01-01)

- While solving a coding or build quest you can ask for a hint, or say you couldn't solve it: you're taught the idea, and it comes back as a review.
- A duel, boss or progress check is no longer lost when a verdict fails: try again. The final boss asks about areas you haven't faced.
- Boss XP counts once a day.
- Fixed: a link search in the middle of a quest could replace the quest's instructions.
- Fixed: topic names without the letters a-z or digits all became one topic; check scores didn't compare when skill names differed only in capitals; `/hint` during a check was saved as an answer.
- A new duel topic asks for its area, a boss gap without a topic becomes one, "Change my plan" can switch the problem list, and after today's quests you see what else is waiting.

## 0.9.1 (2026-12-31)

- With your LeetCode cookie saved, `quest` reads your accepted submission instead of asking for a solution file.
- For LeetCode problems you can paste your code instead of saving a file first.
- Setup asks about your roles, tools, experience, date and time for an interview goal. Boss and duel show the score and summary, and after a problem you hear about a better approach.

## 0.9.0 (2026-12-29)

- Optional reminder when you start, resume or clear Claude Code on other work: `quest nudge on`, or from the menu. Off until you say yes.

## 0.8.1 (2026-12-29)

- Setup offers the leaderboards once your plan is made. You can skip.

## 0.8.0 (2026-12-29)

- The interview template asks your roles, stack, experience and time, and fits the plan to them.
- Fixed: adding your own problem set to a template plan failed.
- A new pattern starts with a worked example.
- When planning, a message can name a file along with what you want, such as your resume and your goal.
- After three problems of a pattern, its name is hidden until you've answered.
- Every second review of a problem asks you to solve it again.
- A pass is provisional until you repeat it days later; `quest stats` shows both counts.

## 0.7.1 (2026-12-29)

- Setup asks which problem list you want: Blind 75, NeetCode 150 or your own.
- The Claude Code and Claude app skills show where to learn and ask about the problem list. New: `quest problems`.
- Export and import carry your problem list, ticked links and study lists.
- Links are cleared before an interview, and a topic is searched once, not twice.
- Fixed: Blind 75 now also decides which topic comes up; "Find fresh links" searches again; Resources includes topics you added; adding your own set no longer starts a change meant for tomorrow.

## 0.7.0 (2026-12-29)

- Quests and duels show where to learn the topic: your own links from your plan material, and a few Pip finds. They come back after a partial or miss.
- Choose Blind 75, NeetCode 150, or your own set: describe it or share a list, check what Pip collects, and it comes first. A goal that names Blind 75 starts with it.
- A review offers your saved study list, and Resources on the menu lets you read and tick off what you have.

## 0.6.5 (2026-12-29)

- After a share card is made, pick LinkedIn, X or WhatsApp: a new post opens with the caption filled in and the picture is copied, ready to paste.

## 0.6.4 (2026-12-29)

- An answer that starts with "/", such as an API path, is no longer refused as an unknown command.

## 0.6.3 (2026-12-29)

- While Pip works, the steps show under the loading bar: each web search, page read and app opened.
- The loading bar is now a slim cyan streak.

## 0.6.2 (2026-12-29)

- Every coding quest now names a problem and links to it, also in plans that list none. Today's quests gain theirs.
- A coding quest can show the pattern first, with fresh blogs and videos.
- The interview prep template holds the NeetCode 150 problems (without the paid-only ones) and more design topics.
- Double-click selects a word and a third click the line, and copies it.
- Skipping the leaderboard offer brings it back a week later, three times in all, with "Don't ask again".

## 0.6.1 (2026-12-29)

- The Leaderboards menu shows who is signed in, and "Turn off on this computer" is now "Log out on this computer".

## 0.6.0 (2026-12-29)

- `quest` and the chat now use the whole screen, so old screens no longer pile up. Scroll the conversation with the mouse wheel or PgUp and PgDn, drag to copy, and click menus.
- Your terminal is as it was when you leave.
- Leaderboards moved up the menu, the game offers them once, and the home screen shows a rotating pro tip.
- The website's leaderboard has a new look: a podium, a row for each player, how points work and a username lookup.
- `quest screen plain` (or `DEVQUEST_SCREEN=plain`) keeps the earlier display.

## 0.5.2 (2026-12-29)

- A new line in answers and chat: Shift+Enter, or Ctrl+J where a terminal can't report Shift. Enter still sends.

## 0.5.1 (2026-12-29)

- Leaderboards no longer repeat the fair-play line under every board, and `quest board preview` no longer shows the server's address.

## 0.5.0 (2026-12-29)

- Optional leaderboards: boards for groups of friends (`quest group`, `quest board`) and a public one for people who turn private off. Off until you sign in with GitHub.
- "Leaderboards" in the game menu, `/board` in the chat, and pages on the website for the public board, your own data and privacy.

## 0.4.1 (2026-12-29)

- `/note`, `/undo`, `/share` and `/stats` in Ask Pip, run by DevQuest without using your plan's limits.
- `/quest-plan` in the chat no longer clears the conversation.
- The landing page's card pictures load sooner.
- The website moved to https://devquest-claude.pages.dev/, and share captions link there.

## 0.4.0 (2026-12-29)

- Your own notes on a topic: `quest note`, and "My notes" in the menu, for a quest's topic, another one or a new one. Write several lines, add more later or edit what you saved.
- Ask Claude to keep or change a note: in Ask Pip, Claude Code or the Claude app.
- Pip is at the top of every screen.
- macOS support, not tested: share cards open in the viewer, and the setup steps are in the README.
- Pip keeps still on every screen when the plan says `fun = false`.

## 0.3.0 (2026-12-29)

- `quest undo`, and "Undo last entry" in the menu: remove an entry saved by mistake, with its proof and XP.
- `quest doctor`: checks what DevQuest needs and says how to fix what is missing.
- Share cards can show names and notes written in Cyrillic, Greek and more accented Latin letters, in Noto Sans.
- A new share card: light tiles, an XP chart and the web address, saved in square, story and wide shapes.
- A new landing page.
- For development: `uv run python tests/check_links.py` checks the template's LeetCode links.

## 0.2.4 (2026-12-29)

- `quest --version`, and the version on the home screen.

## 0.2.3 (2026-12-29)

- Pip's replies are spaced out, with the question in its own box.
- A tip on how to answer shows as grey text inside the input line. Up to three replies are offered: the arrows
  switch between them and Tab types one in.
- Fewer Opus messages: planning is talked over on Sonnet and only the plan is written on
  Opus; chat moves back to Sonnet after three ordinary messages.
- Do today's quests in any order.

## 0.2.2 (2026-12-29)

- Fixed: `/exit` or another unknown command while planning ended DevQuest with an error.
- Share captions link to https://devquest-claude.vercel.app/

## 0.2.1 (2026-12-29)

- A new illustrated share card with Pip, offered at about 70% and 100% of today's quests.
- Share captions say where to get DevQuest, and there is a landing page in `site/`.
- While planning, `/apps` (or mentioning Notion) reads from your connected apps, read only, after you agree.
- Restored on DevQuest's screen: the home screen's comeback, level-gate, phase, weakest-topic and level 50 lines; check scores; a starting check after setup; PDF links; duels on any topic for up to 30 minutes; the rules for problem lists.

## 0.2.0 (2026-12-29)

- `quest` is the only command you need: it sets up on first run.
- The game runs on DevQuest's own screen, with Pip, loading bars and animations.
- Chat with files, commands, web search and MCP servers, with model, context and usage shown.
- Study lists or a short lesson before concept quests and duels.
- `quest plan` and `/quest-plan` change your plan by conversation.
- DevQuest tells you when there is an update, and `quest update` installs it.
- Fixed: installing with `npx` left out files, so the first run crashed.

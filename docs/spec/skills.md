## Skills

Install these to `~/.claude/skills`, so they work in every repo.

- Use these exact names. The `quest-` prefix avoids clashes with Claude Code's own commands and other skills, so never add short versions such as `/plan` or `/review`.
- Each skill's description must mention DevQuest and say to use it only for DevQuest, so it doesn't start during normal coding, planning or code review.
- If `install.py` finds a skill with the same name that it didn't create, it skips that skill and says so clearly.

- `/quest-setup`: makes the first plan, as described above. If a plan already exists, it asks before starting over and keeps all history.
- `/quest-menu`: the home screen inside Claude Code, with stats and an arrow-key menu of every action. `quest play` opens on it.
- `/quest`: runs today's tasks one at a time and logs each result. Concept quests and duels first offer a study list (points to cover, with articles and videos searched for on demand) or a short lesson.
- `/quest-duel [topic]`: a mock HLD, LLD, backend or AI agent interview. Asks one question at a time and challenges failures, scale and trade-offs. Ends with a score out of 5, what I missed and a 5-line summary, then logs it.
- `/quest-review`: quizzes me on due items one at a time and logs each result.
- `/quest-boss`: a 45-minute mock interview, once a week by default. Mixes one coding problem with one design question, chosen from weak and recent topics. No hints. Ends with an honest result, the three biggest gaps, and reviews added for them.
- `/quest-learn`: saves something I learned today, at work or anywhere else. Asks me to explain it in my own words, corrects mistakes, then adds it as a topic with reviews. Reminds me not to save company code, customer data or internal documents.
- `/quest-check`: a progress test, described below.
- `/quest-report`: explains the progress report, described under Progress check.
- `/quest-plan`: changes the plan in plain words, such as "add Kafka" or "move my goal by two weeks". Also accepts new material, such as an updated resume or a job description, and asks follow-up questions if needed. Shows the change, waits for a yes, then uses `quest plan apply --yes`.

In these skills, "me" means whoever is using DevQuest. Read their name, level and goal from the plan.

The skills show where to learn each topic and ask which problem list to work through, as the game does. `quest today --json` gives each quest's `resources` and the `problem_list`.

Rules for every skill:

- In every skill except `/quest-setup` and `/quest-plan`, I answer first. Never give the full answer before I try.
- Give hints only when I ask, smallest first.
- Be honest and specific. No empty praise.
- Change DevQuest data only through the `quest` command, with no pipes, `&&`, environment variables or other shell-specific syntax. `/quest-setup` and `/quest-plan` can also read the files, links and connected apps the user points to, but must not change them.
- Keep each `SKILL.md` under 80 lines.

## Claude chat skill

Also build one skill called `devquest` for the Claude app (web, desktop and phone). It can't reach the local database or the `quest` command, so it works with files.

- It runs first-time setup, quests, duels, bosses, reviews, things learned, progress checks and plan changes with the same teaching rules.
- With a `quest export` file attached, it uses my plan, weak topics and due reviews. Without one, it asks for a topic and still works.
- Notes the user asks it to keep go in the results file's `topic_notes`, and are added on import.
- At the end it creates a `devquest-results.json` file, which I load with `quest import`. Plan changes come back as a TOML file for `quest plan apply`.
- LeetCode and build tasks done in chat are saved without XP until I add proof with `quest prove ATTEMPT_ID`. Duels and reviews earn XP from their summary.
- The CLI checks every imported file and calculates the XP itself. It never trusts XP values in the file.
- `uv run package_skill.py` creates `dist/devquest.zip`: one `devquest` folder with `SKILL.md` at its top level, ready to upload to Claude.
- Keep the shared teaching rules in one source file that both kinds of skill are built from.

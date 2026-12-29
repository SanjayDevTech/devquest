# Database

```sql
meta(key PK, value)                     -- schema version, peak level
plan_versions(id PK, sha, toml, applied_at, effective_from)
topics(id PK, title, area, source, created_on, archived_on)
daily_tasks(day, slot, task_type, topic_id, item_id, attempt_id,
            PK(day, slot))
attempts(id PK /*uuid*/, day, created_at, task_type, topic_id, area,
         item_id, difficulty, result, hints, minutes, score, notes,
         base_xp, plan_sha, source)
proofs(attempt_id PK, kind, fingerprint, detail)
attempt_topics(attempt_id, topic_id, area, role)   -- covered | gap
checks(id PK, day, kind, status, minutes, postponed_to)
check_scores(check_id, skill_id, score)
check_answers(check_id, n, skill_id, question, answer)
message_history(category, message_id, shown_at)
```

## Leaderboards

No new tables on the player's computer. `meta` keeps `board_user`, `board_handle`, `board_device`, `board_sent` and `board_tried_at`, none of which are exported. The sign-in is in `board.token`, outside the database.

`meta` also keeps the learning choices: `problem_list`, `own_set` and `links_read`. These, and the study lists in the `study` folder, are in an export as `settings` and `study`; an import keeps what is already on the machine.

The server's own database is defined in `server/migrations/`: `users`, `devices`, `web_access`, `days`, `weeks`, `groups`, `members`, `snapshots` and `limits` (rate-limit counters).

## Saved with every attempt

- `day` is the local date. `task_type` is the activity type (LeetCode, concept, duel, build, review, boss, learned, or a plan's own type).
- `area` is the skill area as it was at the time.
- `difficulty` is `easy`, `medium`, `hard` or empty. It comes from the LeetCode problem, otherwise from `quest log --difficulty`.
- `score` is 0 to 5 or empty.
- **First try or repeat** is worked out from history, not stored, so it stays correct after importing from another machine. A repeat is the same topic, problem and type seen before. Every review is a repeat.
- **Boss:** `topic_id`, `area` and `difficulty` are empty on the attempt. Its two topics go in `attempt_topics` as `covered`, and its gaps as `gap`. It needs a score out of 5.

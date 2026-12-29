# DevQuest plan file

One TOML file. Unknown settings are rejected. IDs use lower-case letters, digits and hyphens.

```toml
name = "Backend growth"              # required
background = "Two years of web work" # short, no contact details
fun = true                           # false turns animations off

[goal]
text = "Pass backend interviews"
date = "YYYY-MM-DD"                  # optional
date_status = "tentative"            # none (no date), tentative or fixed

[review]
intervals = [1, 3, 7, 14]            # days, shortest first

[xp]                                 # optional, 5 to 50 each: duel, review, learned
duel = 40

[boss]
every_days = 7                       # how often a boss is offered

[[tasks]]                            # at least one
id = "leetcode"                      # leetcode, concept, build, or your own id
title = "LeetCode problem"
xp = 30                              # 5 to 50; required for your own ids
xp_hints = 15                        # XP when hints were used
areas = ["LeetCode"]                 # topic areas to pick from
count = 1

[[tasks]]
id = "write-essay"                   # a custom task type
title = "Write a short essay"
proof = "summary"                    # summary, commit, test, file, or code (any of the last three)
xp = 25
schedule = "weekdays"                # daily (default), weekly or weekdays
weekdays = ["sat"]                   # mon tue wed thu fri sat sun

[[topics]]
id = "arrays"
title = "Arrays and hashing"
area = "LeetCode"

[[topics.problems]]                  # optional; title, difficulty and link only
title = "Two Sum"
difficulty = "easy"                  # easy, medium or hard
url = "https://leetcode.com/problems/two-sum/"

[[topics.resources]]                 # optional; where to learn this topic
title = "Hashing explained"          # only links the player shared, exactly as written
url = "https://example.com/hashing"

[[phases]]                           # optional dated phases
name = "Interview eve"
start = "YYYY-MM-DD"
end = "YYYY-MM-DD"                   # inclusive; the normal plan returns afterwards
focus = ["arrays", "HLD"]            # topic ids or areas, optional
tasks = ["concept"]                  # task ids that replace the daily mix, optional
```

- `leetcode` and `build` need code proof. `concept` needs a summary.
- `duel`, `boss`, `review` and `learned` are built in; don't define them as tasks. Boss XP and level rules can't change.
- When phases overlap, the shortest one wins.

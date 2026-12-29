# devquest-results.json

UTF-8 JSON. Leave out sections with nothing in them. Never add XP.

```json
{
  "format": "devquest-results",
  "version": 1,
  "topics": [{"id": "kafka", "title": "Kafka", "area": "Backend"}],
  "topic_notes": [{"topic": "caching", "date": "YYYY-MM-DD", "text": "TTL plus jitter."}],
  "attempts": [
    {
      "date": "YYYY-MM-DD",
      "type": "duel",
      "topic": "caching",
      "result": "partial",
      "hints": 0,
      "minutes": 25,
      "score": 3,
      "notes": "What they covered and what they missed."
    }
  ],
  "checks": [
    {
      "date": "YYYY-MM-DD",
      "minutes": 30,
      "scores": {"backend": 3},
      "answers": [{"skill": "backend", "question": "...", "answer": "..."}]
    }
  ]
}
```

- `topics`: only topics that aren't in the export. IDs are lower-case letters, digits and hyphens.
- `date`: the day it happened. Never a future date.
- `type`: leetcode, concept, duel, build, review, boss, learned, or a task id from the plan.
- `topic_notes`: notes the player asked to keep, in their words. They are added to the topic and earn no XP.
- `result`: pass, partial or miss.
- `topic` is required except for boss and custom tasks. Add `item` (problem id) and `difficulty` for problems; a review of a problem needs the same `item`.
- `notes`: required for everything except leetcode and build.
- A boss has no `topic`. It needs `score`, `"covered": [two topic ids or more]` and `"gaps": [up to three topic ids]`.

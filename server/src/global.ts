/** The public board: only people who turned private off. No sign-in. */

import { after, Refused } from "./http.ts";
import type { Context } from "./http.ts";
import { addDays, isoDay, rank, weekOf } from "./score.ts";

const TOP = 100;
const KEPT_SECONDS = 5 * 60;

export async function globalBoard(context: Context): Promise<unknown> {
  const period = new URL(context.request.url).searchParams.get("period") ?? "week";
  if (period !== "week" && period !== "last") throw new Refused(400, "Unknown period.");
  const thisWeek = weekOf(isoDay(context.now));
  const week = period === "last" ? addDays(thisWeek, -7) : thisWeek;
  const { DB } = context.env;
  const saved = await DB.prepare("SELECT body FROM snapshots WHERE week = ? AND made_at > ?")
    .bind(week, after(context.now, -KEPT_SECONDS))
    .first<{ body: string }>();
  if (saved) return JSON.parse(saved.body);
  const { results } = await DB.prepare(
    "SELECT u.handle, w.active_days, w.points FROM weeks w JOIN users u ON u.id = w.user_id " +
      "WHERE w.week = ? AND u.private = 0 AND u.banned = 0 " +
      "ORDER BY w.active_days DESC, w.points DESC, u.handle LIMIT ?",
  )
    .bind(week, TOP)
    .all<{ handle: string; active_days: number; points: number }>();
  const made = { week, made_at: context.now.toISOString(), rows: rank(results) };
  await DB.prepare(
    "INSERT INTO snapshots (week, made_at, body) VALUES (?, ?, ?) " +
      "ON CONFLICT (week) DO UPDATE SET made_at = excluded.made_at, body = excluded.body",
  )
    .bind(week, made.made_at, JSON.stringify(made))
    .run();
  return made;
}

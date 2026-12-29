/** Every rule of the leaderboard: points, caps, dates and ranking. Pure functions only. */

export const POINTS: Record<string, number> = {
  leetcode: 30,
  leetcode_hint: 15,
  concept: 20,
  duel: 40,
  build: 40,
  review: 10,
  learned: 15,
  custom: 20,
  boss_pass: 150,
  boss_done: 100,
};

export const DAILY_CAP = 250; // bosses are on top of this
export const ATTEMPTS_PER_DAY = 50;
export const DAYS_LATE = 3;
export const DAYS_AHEAD = 1;

/** `[attempt id, kind]` */
export type Entry = [string, string];

export type Score = { activeDays: number; points: number };

export function isoDay(moment: Date): string {
  return moment.toISOString().slice(0, 10);
}

export function addDays(day: string, days: number): string {
  const moment = new Date(`${day}T00:00:00Z`);
  moment.setUTCDate(moment.getUTCDate() + days);
  return isoDay(moment);
}

export function isDay(value: unknown): value is string {
  return (
    typeof value === "string" &&
    /^\d{4}-\d{2}-\d{2}$/.test(value) &&
    !Number.isNaN(Date.parse(`${value}T00:00:00Z`)) &&
    addDays(value, 0) === value
  );
}

/** The Monday of the week a day is in. */
export function weekOf(day: string): string {
  const weekday = new Date(`${day}T00:00:00Z`).getUTCDay(); // Sunday is 0
  return addDays(day, -((weekday + 6) % 7));
}

/** The days an upload may still change, oldest first. */
export function window(today: string): string[] {
  const days = [];
  for (let offset = -DAYS_LATE; offset <= DAYS_AHEAD; offset++) days.push(addDays(today, offset));
  return days;
}

/** Points for one day: one boss, one learned entry, and everything else capped. */
export function dayPoints(kinds: string[]): { before: number; counted: number } {
  let boss = 0;
  let learned = 0;
  let rest = 0;
  let before = 0;
  for (const kind of kinds) {
    const points = POINTS[kind] ?? 0;
    before += points;
    if (kind.startsWith("boss_")) boss = Math.max(boss, points);
    else if (kind === "learned") learned = points;
    else rest += points;
  }
  return { before, counted: boss + Math.min(rest + learned, DAILY_CAP) };
}

/** Kinds per day, counting each attempt once however many computers sent it. */
export function merge(rows: { day: string; entries: Entry[] }[]): Map<string, string[]> {
  const seen = new Set<string>();
  const days = new Map<string, string[]>();
  for (const row of [...rows].sort((a, b) => a.day.localeCompare(b.day))) {
    for (const [id, kind] of row.entries) {
      if (seen.has(id)) continue;
      seen.add(id);
      const kinds = days.get(row.day) ?? [];
      kinds.push(kind);
      days.set(row.day, kinds);
    }
  }
  return days;
}

export function total(days: Map<string, string[]>): Score {
  let activeDays = 0;
  let points = 0;
  for (const kinds of days.values()) {
    const counted = dayPoints(kinds).counted;
    points += counted;
    if (counted > 0) activeDays += 1;
  }
  return { activeDays, points };
}

/** Best first: active days, then points. Ties share a rank. */
export function rank<T extends { active_days: number; points: number; handle: string }>(
  rows: T[],
): (T & { rank: number })[] {
  const sorted = [...rows].sort(
    (a, b) =>
      b.active_days - a.active_days || b.points - a.points || a.handle.localeCompare(b.handle),
  );
  const ranked: (T & { rank: number })[] = [];
  sorted.forEach((row, index) => {
    const above = ranked[index - 1];
    const tied = above && above.active_days === row.active_days && above.points === row.points;
    ranked.push({ ...row, rank: tied ? above.rank : index + 1 });
  });
  return ranked;
}

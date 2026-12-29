/** Groups of friends and their boards. Only members see anything about a group. */

import { body, limit, Refused } from "./http.ts";
import type { Context } from "./http.ts";
import { addDays, isoDay, rank, weekOf } from "./score.ts";
import { caller } from "./users.ts";
import type { Caller } from "./users.ts";

export const MEMBERS = 50;
export const GROUPS = 10;
const LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"; // none that look alike

type Group = { id: number; name: string; code: string; owner_id: number };

function newCode(): string {
  return [...crypto.getRandomValues(new Uint8Array(10))]
    .map((byte) => LETTERS[byte % LETTERS.length])
    .join("");
}

async function player(context: Context): Promise<Caller> {
  const who = await caller(context);
  if (who.banned) throw new Refused(403, "This account has been removed from the leaderboards.");
  return who;
}

/** The group, if the caller is in it. Anyone else is told it doesn't exist. */
async function joined(context: Context, id: number, user: number): Promise<Group> {
  const group = await context.env.DB.prepare(
    "SELECT g.* FROM groups g JOIN members m ON m.group_id = g.id " +
      "WHERE g.id = ? AND m.user_id = ? AND m.removed_at IS NULL",
  )
    .bind(id, user)
    .first<Group>();
  if (!group) throw new Refused(404, "No such group.");
  return group;
}

async function owned(context: Context, id: number, user: number): Promise<Group> {
  const group = await joined(context, id, user);
  if (group.owner_id !== user) throw new Refused(403, "Only the group's owner can do that.");
  return group;
}

async function room(context: Context, user: number): Promise<void> {
  const row = await context.env.DB.prepare(
    "SELECT COUNT(*) AS n FROM members WHERE user_id = ? AND removed_at IS NULL",
  )
    .bind(user)
    .first<{ n: number }>();
  if ((row?.n ?? 0) >= GROUPS) throw new Refused(400, `You can be in ${GROUPS} groups at most.`);
}

export async function list(context: Context): Promise<unknown> {
  const who = await player(context);
  const { results } = await context.env.DB.prepare(
    "SELECT g.id, g.name, g.owner_id = ?1 AS owner, " +
      "(SELECT COUNT(*) FROM members x WHERE x.group_id = g.id AND x.removed_at IS NULL) AS members " +
      "FROM members m JOIN groups g ON g.id = m.group_id " +
      "WHERE m.user_id = ?1 AND m.removed_at IS NULL ORDER BY g.name, g.id",
  )
    .bind(who.id)
    .all<{ id: number; name: string; owner: number; members: number }>();
  return { groups: results.map((group) => ({ ...group, owner: !!group.owner })) };
}

export async function create(context: Context): Promise<unknown> {
  const who = await player(context);
  const { name } = await body(context);
  // Claude may read group names, so they carry nothing but words.
  const clean = typeof name === "string" ? name.trim().replace(/ +/g, " ") : "";
  if (!/^[\p{L}\p{N}][\p{L}\p{M}\p{N} -]{0,29}$/u.test(clean)) {
    throw new Refused(400, "A group name is up to 30 letters, digits, spaces and hyphens.");
  }
  await limit(context, "create", String(who.id), 20, 3600);
  await room(context, who.id);
  const { DB } = context.env;
  const now = context.now.toISOString();
  const code = newCode();
  const group = await DB.prepare(
    "INSERT INTO groups (name, code, owner_id, created_at) VALUES (?, ?, ?, ?) RETURNING id",
  )
    .bind(clean, code, who.id, now)
    .first<{ id: number }>();
  if (!group) throw new Refused(500, "Couldn't make the group.");
  await DB.prepare("INSERT INTO members (group_id, user_id, joined_at) VALUES (?, ?, ?)")
    .bind(group.id, who.id, now)
    .run();
  return { id: group.id, name: clean, code };
}

export async function join(context: Context): Promise<unknown> {
  const who = await player(context);
  await limit(context, "join", String(who.id), 20, 3600); // codes can't be guessed at speed
  const { code } = await body(context);
  const { DB } = context.env;
  const group = await DB.prepare("SELECT * FROM groups WHERE code = ?")
    .bind(typeof code === "string" ? code.trim().toUpperCase() : "")
    .first<Group>();
  if (!group) throw new Refused(404, "No group has that code. Ask for the current one.");
  const before = await DB.prepare("SELECT removed_at FROM members WHERE group_id = ? AND user_id = ?")
    .bind(group.id, who.id)
    .first<{ removed_at: string | null }>();
  if (before?.removed_at) throw new Refused(403, "The owner removed you from this group.");
  if (!before) {
    await room(context, who.id);
    const count = await DB.prepare(
      "SELECT COUNT(*) AS n FROM members WHERE group_id = ? AND removed_at IS NULL",
    )
      .bind(group.id)
      .first<{ n: number }>();
    if ((count?.n ?? 0) >= MEMBERS) throw new Refused(400, "That group is full.");
    await DB.prepare("INSERT INTO members (group_id, user_id, joined_at) VALUES (?, ?, ?)")
      .bind(group.id, who.id, context.now.toISOString())
      .run();
  }
  return { id: group.id, name: group.name };
}

export async function board(context: Context, id: number): Promise<unknown> {
  const who = await player(context);
  const group = await joined(context, id, who.id);
  const period = new URL(context.request.url).searchParams.get("period") ?? "week";
  if (!["week", "last", "all"].includes(period)) throw new Refused(400, "Unknown period.");
  const thisWeek = weekOf(isoDay(context.now));
  const week = period === "last" ? addDays(thisWeek, -7) : thisWeek;
  const { results } = await context.env.DB.prepare(
    "SELECT u.id, u.handle, COALESCE(SUM(w.active_days), 0) AS active_days, " +
      "COALESCE(SUM(w.points), 0) AS points FROM members m " +
      "JOIN users u ON u.id = m.user_id " +
      "LEFT JOIN weeks w ON w.user_id = u.id AND (?2 = 'all' OR w.week = ?3) " +
      "WHERE m.group_id = ?1 AND m.removed_at IS NULL AND u.banned = 0 GROUP BY u.id, u.handle",
  )
    .bind(group.id, period, week)
    .all<{ id: number; handle: string; active_days: number; points: number }>();
  return {
    group: { id: group.id, name: group.name },
    period,
    week: period === "all" ? null : week,
    rows: rank(results).map(({ id: user, ...row }) => ({ ...row, you: user === who.id })),
  };
}

export async function code(context: Context, id: number, reset: boolean): Promise<unknown> {
  const who = await player(context);
  const group = await owned(context, id, who.id);
  if (!reset) return { code: group.code };
  const next = newCode();
  await context.env.DB.prepare("UPDATE groups SET code = ? WHERE id = ?").bind(next, id).run();
  return { code: next };
}

/**
 * Take a member out. `barred` keeps a row so they can't rejoin. An owner's group passes to the
 * longest-standing member, and a group with nobody left is deleted.
 */
export async function removeMember(context: Context, id: number, user: number, barred: boolean) {
  const { DB } = context.env;
  await (barred
    ? DB.prepare("UPDATE members SET removed_at = ? WHERE group_id = ? AND user_id = ?").bind(
        context.now.toISOString(),
        id,
        user,
      )
    : DB.prepare("DELETE FROM members WHERE group_id = ? AND user_id = ? AND removed_at IS NULL").bind(
        id,
        user,
      )
  ).run();
  const next = await DB.prepare(
    "SELECT user_id FROM members WHERE group_id = ? AND removed_at IS NULL " +
      "ORDER BY joined_at, user_id LIMIT 1",
  )
    .bind(id)
    .first<{ user_id: number }>();
  if (!next) await erase(context, id);
  else {
    await DB.prepare("UPDATE groups SET owner_id = ? WHERE id = ? AND owner_id = ?")
      .bind(next.user_id, id, user)
      .run();
  }
}

async function erase(context: Context, id: number) {
  const { DB } = context.env;
  await DB.batch([
    DB.prepare("DELETE FROM members WHERE group_id = ?").bind(id),
    DB.prepare("DELETE FROM groups WHERE id = ?").bind(id),
  ]);
}

export async function leave(context: Context, id: number): Promise<unknown> {
  const who = await player(context);
  await joined(context, id, who.id);
  await removeMember(context, id, who.id, false);
  return {};
}

export async function remove(context: Context, id: number, handle: string): Promise<unknown> {
  const who = await player(context);
  await owned(context, id, who.id);
  const member = await context.env.DB.prepare(
    "SELECT u.id FROM members m JOIN users u ON u.id = m.user_id " +
      "WHERE m.group_id = ? AND m.removed_at IS NULL AND u.handle = ? COLLATE NOCASE",
  )
    .bind(id, handle)
    .first<{ id: number }>();
  if (!member) throw new Refused(404, "Nobody by that name is in this group.");
  if (member.id === who.id) throw new Refused(400, "To go yourself, leave the group.");
  await removeMember(context, id, member.id, true);
  return {};
}

export async function destroy(context: Context, id: number): Promise<unknown> {
  const who = await player(context);
  await owned(context, id, who.id);
  await erase(context, id);
  return {};
}

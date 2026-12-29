/** Sign-in with GitHub's device flow, the player's own data and the website. */

import { address, after, body, limit, Refused, secret, sha256 } from "./http.ts";
import type { Context } from "./http.ts";
import { removeMember } from "./groups.ts";
import { ATTEMPTS_PER_DAY, addDays, dayPoints, isDay, isoDay, merge, POINTS, total, weekOf, window } from "./score.ts";
import type { Entry } from "./score.ts";

export const COMPUTERS = 5;
const LINK_SECONDS = 5 * 60;
const SESSION_SECONDS = 24 * 60 * 60;

export type User = { id: number; handle: string; private: number; banned: number };
export type Caller = User & { kind: "device" | "session"; device: string; tokenHash: string };

/** Who sent the request. A website session may only read its owner's data and set private. */
export async function caller(context: Context, web = false): Promise<Caller> {
  const token = /^Bearer ([\w-]{20,200})$/.exec(context.request.headers.get("Authorization") ?? "");
  const refused = new Refused(401, "You're signed out. Run: quest board on");
  if (!token) throw refused;
  const hash = await sha256(token[1]);
  const { DB } = context.env;
  let row = await DB.prepare(
    "SELECT u.id, u.handle, u.private, u.banned, d.device_id AS device, 'device' AS kind " +
      "FROM devices d JOIN users u ON u.id = d.user_id WHERE d.token_hash = ?",
  )
    .bind(hash)
    .first<Caller>();
  if (!row && web) {
    row = await DB.prepare(
      "SELECT u.id, u.handle, u.private, u.banned, '' AS device, 'session' AS kind " +
        "FROM web_access w JOIN users u ON u.id = w.user_id " +
        "WHERE w.hash = ? AND w.kind = 'session' AND w.expires_at > ?",
    )
      .bind(hash, context.now.toISOString())
      .first<Caller>();
  }
  if (!row) throw web ? new Refused(401, "This page has signed out. Run: quest board web") : refused;
  return { ...row, tokenHash: hash };
}

function notBanned(user: { banned: number }): void {
  if (user.banned) throw new Refused(403, "This account has been removed from the leaderboards.");
}

async function github(context: Context, url: string, init: RequestInit): Promise<Record<string, unknown>> {
  try {
    const response = await context.fetch(url, {
      ...init,
      headers: { Accept: "application/json", "User-Agent": "devquest", ...init.headers },
    });
    return (await response.json()) as Record<string, unknown>;
  } catch {
    throw new Refused(502, "GitHub didn't answer. Try again in a moment.");
  }
}

export async function loginStart(context: Context): Promise<unknown> {
  await limit(context, "login", address(context), 10, 3600);
  const { DB, GITHUB_CLIENT_ID } = context.env;
  await DB.prepare("DELETE FROM limits WHERE expires_at < ?").bind(context.now.toISOString()).run();
  const found = await github(context, "https://github.com/login/device/code", {
    method: "POST",
    body: new URLSearchParams({ client_id: GITHUB_CLIENT_ID }), // no scope: no permissions
  });
  if (typeof found.device_code !== "string") {
    throw new Refused(502, "GitHub refused to start a sign-in. Try again later.");
  }
  const { device_code, user_code, verification_uri, interval, expires_in } = found;
  return { device_code, user_code, verification_uri, interval, expires_in };
}

export async function loginFinish(context: Context): Promise<unknown> {
  const { device_code, device_id } = await body(context);
  if (typeof device_code !== "string" || device_code.length > 200) {
    throw new Refused(400, "No sign-in to finish.");
  }
  if (typeof device_id !== "string" || !/^[0-9a-f]{32}$/.test(device_id)) {
    throw new Refused(400, "That computer id isn't valid.");
  }
  await limit(context, "finish", address(context), 300, 3600);
  const found = await github(context, "https://github.com/login/oauth/access_token", {
    method: "POST",
    body: new URLSearchParams({
      client_id: context.env.GITHUB_CLIENT_ID,
      device_code,
      grant_type: "urn:ietf:params:oauth:grant-type:device_code",
    }),
  });
  if (found.error === "authorization_pending") return { status: "pending" };
  if (found.error === "slow_down") return { status: "pending", slower: true };
  if (typeof found.access_token !== "string") {
    throw new Refused(400, "The sign-in was refused or ran out of time. Start again.");
  }
  // Read the id and username, then let the GitHub token go. It is never stored or passed on.
  const profile = await github(context, "https://api.github.com/user", {
    headers: { Authorization: `Bearer ${found.access_token}` },
  });
  if (typeof profile.id !== "number" || typeof profile.login !== "string") {
    throw new Refused(502, "GitHub didn't say who you are. Try again.");
  }
  const { DB } = context.env;
  const now = context.now.toISOString();
  const user = await DB.prepare(
    "INSERT INTO users (github_id, handle, created_at) VALUES (?, ?, ?) " +
      "ON CONFLICT (github_id) DO UPDATE SET handle = excluded.handle " +
      "RETURNING id, handle, private, banned",
  )
    .bind(profile.id, profile.login, now)
    .first<User>();
  if (!user) throw new Refused(500, "Couldn't save the account.");
  notBanned(user);
  const token = secret();
  await DB.batch([
    DB.prepare(
      "INSERT INTO devices (user_id, device_id, token_hash, created_at) VALUES (?, ?, ?, ?) " +
        "ON CONFLICT (user_id, device_id) DO UPDATE SET token_hash = excluded.token_hash, " +
        "created_at = excluded.created_at, last_sync_at = NULL",
    ).bind(user.id, device_id, await sha256(token), now),
    // Past the limit, the computer unused the longest is signed out. What it sent is kept.
    DB.prepare(
      "DELETE FROM devices WHERE user_id = ?1 AND device_id != ?2 AND device_id NOT IN " +
        "(SELECT device_id FROM devices WHERE user_id = ?1 AND device_id != ?2 " +
        "ORDER BY COALESCE(last_sync_at, created_at) DESC LIMIT ?3)",
    ).bind(user.id, device_id, COMPUTERS - 1),
  ]);
  return { status: "ok", token, user: user.id, handle: user.handle, private: !!user.private };
}

async function storedDays(context: Context, user: number, from: string, to: string) {
  const { results } = await context.env.DB.prepare(
    "SELECT day, entries FROM days WHERE user_id = ? AND day BETWEEN ? AND ?",
  )
    .bind(user, from, to)
    .all<{ day: string; entries: string }>();
  return results.map((row) => ({ day: row.day, entries: JSON.parse(row.entries) as Entry[] }));
}

/** Replace what this computer says about the days still open, then re-score those weeks. */
export async function upload(context: Context): Promise<unknown> {
  const who = await caller(context);
  notBanned(who);
  await limit(context, "upload", `${who.id}:${who.device}`, 30, 3600);
  const { entries } = await body(context);
  if (!Array.isArray(entries)) throw new Refused(400, "Nothing to upload.");
  const open = window(isoDay(context.now));
  const days = new Map<string, Entry[]>();
  for (const entry of entries) {
    const { id, day, kind } = (entry ?? {}) as Record<string, unknown>;
    if (typeof id !== "string" || !/^[0-9a-f]{32}$/.test(id) || !isDay(day)) {
      throw new Refused(400, "An entry in the upload isn't valid.");
    }
    if (typeof kind !== "string" || !Object.hasOwn(POINTS, kind)) {
      throw new Refused(400, "An entry has a kind this server doesn't know.");
    }
    if (!open.includes(day)) continue; // too old or too far ahead
    const list = days.get(day) ?? [];
    if (list.length < ATTEMPTS_PER_DAY) list.push([id, kind]);
    days.set(day, list);
  }
  const { DB } = context.env;
  await DB.batch([
    DB.prepare("DELETE FROM days WHERE user_id = ? AND device_id = ? AND day BETWEEN ? AND ?").bind(
      who.id,
      who.device,
      open[0],
      open[open.length - 1],
    ),
    ...[...days].map(([day, list]) =>
      DB.prepare("INSERT INTO days (user_id, device_id, day, entries) VALUES (?, ?, ?, ?)").bind(
        who.id,
        who.device,
        day,
        JSON.stringify(list),
      ),
    ),
    DB.prepare("UPDATE devices SET last_sync_at = ? WHERE user_id = ? AND device_id = ?").bind(
      context.now.toISOString(),
      who.id,
      who.device,
    ),
  ]);
  for (const week of new Set(open.map(weekOf))) {
    const score = total(merge(await storedDays(context, who.id, week, addDays(week, 6))));
    await (score.points
      ? DB.prepare(
          "INSERT INTO weeks (user_id, week, active_days, points) VALUES (?, ?, ?, ?) " +
            "ON CONFLICT (user_id, week) DO UPDATE SET active_days = excluded.active_days, " +
            "points = excluded.points",
        ).bind(who.id, week, score.activeDays, score.points)
      : DB.prepare("DELETE FROM weeks WHERE user_id = ? AND week = ?").bind(who.id, week)
    ).run();
  }
  return { private: !!who.private };
}

/** A public player's place this week, worked out at most once an hour. */
async function ownRank(context: Context, user: User): Promise<number | null> {
  if (user.private || user.banned) return null;
  const { DB } = context.env;
  const week = weekOf(isoDay(context.now));
  const saved = await DB.prepare("SELECT rank, rank_at FROM users WHERE id = ?")
    .bind(user.id)
    .first<{ rank: number | null; rank_at: string | null }>();
  if (saved?.rank_at && saved.rank_at > after(context.now, -3600) && weekOf(saved.rank_at.slice(0, 10)) === week) {
    return saved.rank;
  }
  const mine = await DB.prepare("SELECT active_days, points FROM weeks WHERE user_id = ? AND week = ?")
    .bind(user.id, week)
    .first<{ active_days: number; points: number }>();
  let rank: number | null = null;
  if (mine) {
    const above = await DB.prepare(
      "SELECT COUNT(*) AS n FROM weeks w JOIN users u ON u.id = w.user_id " +
        "WHERE w.week = ?1 AND u.private = 0 AND u.banned = 0 AND " +
        "(w.active_days > ?2 OR (w.active_days = ?2 AND w.points > ?3))",
    )
      .bind(week, mine.active_days, mine.points)
      .first<{ n: number }>();
    rank = (above?.n ?? 0) + 1;
  }
  await DB.prepare("UPDATE users SET rank = ?, rank_at = ? WHERE id = ?")
    .bind(rank, context.now.toISOString(), user.id)
    .run();
  return rank;
}

/** Everything the server holds about the caller. */
export async function me(context: Context): Promise<unknown> {
  const who = await caller(context, true);
  const { DB } = context.env;
  const [days, weeks, groups, computers] = await Promise.all([
    storedDays(context, who.id, "0000-00-00", "9999-99-99"),
    DB.prepare("SELECT week, active_days, points FROM weeks WHERE user_id = ? ORDER BY week DESC")
      .bind(who.id)
      .all(),
    DB.prepare(
      "SELECT g.name, g.owner_id = m.user_id AS owner FROM members m JOIN groups g " +
        "ON g.id = m.group_id WHERE m.user_id = ? AND m.removed_at IS NULL ORDER BY g.name",
    )
      .bind(who.id)
      .all(),
    DB.prepare(
      "SELECT substr(device_id, 1, 8) AS id, created_at, last_sync_at FROM devices " +
        "WHERE user_id = ? ORDER BY created_at",
    )
      .bind(who.id)
      .all(),
  ]);
  return {
    handle: who.handle,
    private: !!who.private,
    banned: !!who.banned,
    rank: await ownRank(context, who),
    days: [...merge(days)]
      .sort(([a], [b]) => b.localeCompare(a))
      .map(([day, kinds]) => ({ day, kinds, ...dayPoints(kinds) })),
    weeks: weeks.results,
    groups: groups.results,
    computers: computers.results,
  };
}

export async function setPrivate(context: Context): Promise<unknown> {
  const who = await caller(context, true);
  const { private: wanted } = await body(context);
  if (typeof wanted !== "boolean") throw new Refused(400, "private must be true or false.");
  await limit(context, "private", String(who.id), 20, 3600);
  const { DB } = context.env;
  await DB.batch([
    DB.prepare("UPDATE users SET private = ?, rank = NULL, rank_at = NULL WHERE id = ?").bind(
      wanted ? 1 : 0,
      who.id,
    ),
    DB.prepare("DELETE FROM snapshots"), // the global board changes at once
  ]);
  return { private: wanted };
}

export async function forgetDevice(context: Context): Promise<unknown> {
  const who = await caller(context);
  await context.env.DB.prepare("DELETE FROM devices WHERE user_id = ? AND device_id = ?")
    .bind(who.id, who.device)
    .run();
  return {};
}

export async function deleteAccount(context: Context): Promise<unknown> {
  const who = await caller(context);
  const { DB } = context.env;
  const { results } = await DB.prepare("SELECT group_id FROM members WHERE user_id = ?")
    .bind(who.id)
    .all<{ group_id: number }>();
  for (const { group_id } of results) await removeMember(context, group_id, who.id, false);
  const tables = ["devices", "web_access", "days", "weeks", "members"];
  await DB.batch([
    ...tables.map((table) => DB.prepare(`DELETE FROM ${table} WHERE user_id = ?`).bind(who.id)),
    DB.prepare("DELETE FROM snapshots"),
    // A banned account leaves only GitHub's id behind, so the ban holds.
    who.banned
      ? DB.prepare("UPDATE users SET handle = '', rank = NULL, rank_at = NULL WHERE id = ?").bind(who.id)
      : DB.prepare("DELETE FROM users WHERE id = ?").bind(who.id),
  ]);
  return {};
}

export async function webLink(context: Context): Promise<unknown> {
  const who = await caller(context);
  await limit(context, "link", String(who.id), 20, 3600);
  const code = secret();
  const { DB } = context.env;
  await DB.batch([
    DB.prepare("DELETE FROM web_access WHERE user_id = ? AND expires_at < ?").bind(
      who.id,
      context.now.toISOString(),
    ),
    DB.prepare("INSERT INTO web_access (hash, user_id, kind, expires_at) VALUES (?, ?, 'link', ?)").bind(
      await sha256(code),
      who.id,
      after(context.now, LINK_SECONDS),
    ),
  ]);
  return { code };
}

export async function webSession(context: Context): Promise<unknown> {
  const { code } = await body(context);
  const used = new Refused(401, "That link has been used or has run out. Run: quest board web");
  if (typeof code !== "string" || code.length > 200) throw used;
  const { DB } = context.env;
  // Deleting and reading in one step is what makes the link work only once.
  const link = await DB.prepare(
    "DELETE FROM web_access WHERE hash = ? AND kind = 'link' AND expires_at > ? RETURNING user_id",
  )
    .bind(await sha256(code), context.now.toISOString())
    .first<{ user_id: number }>();
  if (!link) throw used;
  const token = secret();
  await DB.prepare("INSERT INTO web_access (hash, user_id, kind, expires_at) VALUES (?, ?, 'session', ?)")
    .bind(await sha256(token), link.user_id, after(context.now, SESSION_SECONDS))
    .run();
  return { token };
}

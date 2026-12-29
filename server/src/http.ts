/** Requests, answers, secrets and rate limits shared by every route. */

export type Env = {
  DB: D1Database;
  GITHUB_CLIENT_ID: string;
  SITE_ORIGIN: string;
};

export type Context = {
  env: Env;
  request: Request;
  now: Date;
  fetch: typeof fetch;
};

/** A refusal the player should read. */
export class Refused extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

const MAX_BODY = 32_000; // bytes; five days of attempts are far smaller

export async function body(context: Context): Promise<Record<string, unknown>> {
  const text = await context.request.text();
  if (text.length > MAX_BODY) throw new Refused(413, "That request is too big.");
  try {
    const value = JSON.parse(text || "{}");
    if (value && typeof value === "object" && !Array.isArray(value)) return value;
  } catch {
    // fall through to the refusal
  }
  throw new Refused(400, "That request isn't JSON.");
}

export async function sha256(text: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

export function secret(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(32));
  return btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function after(moment: Date, seconds: number): string {
  return new Date(moment.getTime() + seconds * 1000).toISOString();
}

/** Allow `max` uses of `name` by `who` in each window, counted in D1. */
export async function limit(
  context: Context,
  name: string,
  who: string,
  max: number,
  seconds: number,
): Promise<void> {
  const { DB } = context.env;
  const slot = Math.floor(context.now.getTime() / 1000 / seconds);
  // Hashed, so no address or account number is stored.
  const key = await sha256(`${name}:${who}:${slot}`);
  const row = await DB.prepare("SELECT count FROM limits WHERE key = ?").bind(key).first<{
    count: number;
  }>();
  if (row && row.count >= max) throw new Refused(429, "Too many tries. Wait a while and try again.");
  // A new window is the moment to clear out the ones that have passed.
  if (!row) await DB.prepare("DELETE FROM limits WHERE expires_at < ?").bind(context.now.toISOString()).run();
  await DB.prepare(
    "INSERT INTO limits (key, count, expires_at) VALUES (?, 1, ?) " +
      "ON CONFLICT (key) DO UPDATE SET count = count + 1",
  )
    .bind(key, after(context.now, seconds))
    .run();
}

export function address(context: Context): string {
  return context.request.headers.get("CF-Connecting-IP") ?? "local";
}

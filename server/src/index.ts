/** DevQuest's leaderboards: a Worker with a D1 database. The website is on Pages. */

import { find, globalBoard } from "./global.ts";
import * as groups from "./groups.ts";
import { Refused } from "./http.ts";
import type { Context, Env } from "./http.ts";
import * as users from "./users.ts";

type Route = [string, RegExp, (context: Context, ...found: string[]) => Promise<unknown>];

const ROUTES: Route[] = [
  ["POST", /^\/api\/login\/start$/, users.loginStart],
  ["POST", /^\/api\/login\/finish$/, users.loginFinish],
  ["PUT", /^\/api\/days$/, users.upload],
  ["GET", /^\/api\/me$/, users.me],
  ["PUT", /^\/api\/me\/private$/, users.setPrivate],
  ["DELETE", /^\/api\/me\/device$/, users.forgetDevice],
  ["DELETE", /^\/api\/me$/, users.deleteAccount],
  ["POST", /^\/api\/web\/link$/, users.webLink],
  ["POST", /^\/api\/web\/session$/, users.webSession],
  ["GET", /^\/api\/global$/, globalBoard],
  ["GET", /^\/api\/global\/find$/, find],
  ["GET", /^\/api\/groups$/, groups.list],
  ["POST", /^\/api\/groups$/, groups.create],
  ["POST", /^\/api\/groups\/join$/, groups.join],
  ["GET", /^\/api\/groups\/(\d+)\/board$/, (c, id) => groups.board(c, Number(id))],
  ["GET", /^\/api\/groups\/(\d+)\/code$/, (c, id) => groups.code(c, Number(id), false)],
  ["POST", /^\/api\/groups\/(\d+)\/code$/, (c, id) => groups.code(c, Number(id), true)],
  ["DELETE", /^\/api\/groups\/(\d+)\/members\/me$/, (c, id) => groups.leave(c, Number(id))],
  ["DELETE", /^\/api\/groups\/(\d+)\/members\/([\w-]{1,39})$/, (c, id, handle) =>
    groups.remove(c, Number(id), handle)],
  ["DELETE", /^\/api\/groups\/(\d+)$/, (c, id) => groups.destroy(c, Number(id))],
];

export async function handle(
  request: Request,
  env: Env,
  now: Date,
  outside: typeof fetch,
): Promise<Response> {
  // Pages sign in with a token in a header, never a cookie, and only the site may call from a browser.
  const headers = {
    "Access-Control-Allow-Origin": env.SITE_ORIGIN,
    "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE",
    "Access-Control-Allow-Headers": "Authorization, Content-Type",
    "Cache-Control": "no-store",
    Vary: "Origin",
  };
  if (request.method === "OPTIONS") return new Response(null, { status: 204, headers });
  const path = new URL(request.url).pathname;
  try {
    for (const [method, pattern, run] of ROUTES) {
      const found = method === request.method && pattern.exec(path);
      if (!found) continue;
      const context = { env, request, now, fetch: outside };
      return Response.json(await run(context, ...found.slice(1)), { headers });
    }
    throw new Refused(404, "There's nothing here.");
  } catch (error) {
    if (error instanceof Refused) {
      return Response.json({ error: error.message }, { status: error.status, headers });
    }
    console.error(error);
    return Response.json(
      { error: "The leaderboard isn't available right now. Try again later." },
      { status: 503, headers },
    );
  }
}

export default {
  fetch: (request: Request, env: Env) => handle(request, env, new Date(), fetch.bind(globalThis)),
};

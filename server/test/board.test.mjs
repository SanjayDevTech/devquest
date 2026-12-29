/** The server against a real local D1, with GitHub faked and the clock set by each test. */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { after, before, beforeEach, test } from "node:test";
import { getPlatformProxy } from "wrangler";

import { handle } from "../src/index.ts";
import { dayPoints, merge, rank, weekOf } from "../src/score.ts";

let proxy;
let env;
let now;
const people = { alice: 1, bob: 2, carol: 3 };

/** GitHub as the server sees it: the device code is the person's name. */
async function github(url, init) {
  if (url.endsWith("/device/code")) return Response.json({ device_code: "x", user_code: "AB-12" });
  if (url.endsWith("/access_token")) {
    const code = init.body.get("device_code");
    return Response.json(
      code in people ? { access_token: code } : { error: "authorization_pending" },
    );
  }
  const name = init.headers.Authorization.slice("Bearer ".length);
  return Response.json({ id: people[name], login: name });
}

async function call(method, path, body, token) {
  const request = new Request(`http://server${path}`, {
    method,
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    body: body && JSON.stringify(body),
  });
  const response = await handle(request, env, now, github);
  return { status: response.status, ...(await response.json()) };
}

const signIn = async (name, computer = "a") =>
  (await call("POST", "/api/login/finish", { device_code: name, device_id: computer.repeat(32) }))
    .token;

const id = (number) => String(number).padStart(32, "0");
const entry = (number, kind = "concept", day = "2031-03-05") => ({ id: id(number), kind, day });
const send = (token, ...entries) => call("PUT", "/api/days", { entries }, token);

before(async () => {
  proxy = await getPlatformProxy({ persist: false });
  env = { ...proxy.env };
  const sql = readFileSync(new URL("../migrations/0001_tables.sql", import.meta.url), "utf8");
  for (const statement of sql.replace(/^--.*$/gm, "").split(";")) {
    if (statement.trim()) await env.DB.prepare(statement).run();
  }
});

beforeEach(async () => {
  now = new Date("2031-03-05T12:00:00Z"); // a made-up Wednesday
  const tables = "users devices web_access days weeks groups members snapshots limits";
  await env.DB.batch(tables.split(" ").map((table) => env.DB.prepare(`DELETE FROM ${table}`)));
});

after(() => proxy.dispose());

test("points, caps and ties", () => {
  assert.equal(weekOf("2031-03-09"), "2031-03-03"); // Sunday belongs to the week before
  assert.equal(dayPoints(Array(10).fill("duel")).counted, 250);
  assert.equal(dayPoints([...Array(10).fill("duel"), "boss_done", "boss_pass"]).counted, 400);
  assert.equal(dayPoints(["learned", "learned"]).counted, 15);
  const twice = merge([
    { day: "2031-03-05", entries: [["a", "concept"]] },
    { day: "2031-03-05", entries: [["a", "concept"], ["b", "review"]] },
  ]);
  assert.deepEqual(twice.get("2031-03-05"), ["concept", "review"]);
  const row = (handle, active_days, points) => ({ handle, active_days, points });
  const ranked = rank([row("c", 1, 500), row("a", 2, 10), row("b", 2, 10)]);
  assert.deepEqual(ranked.map((r) => [r.handle, r.rank]), [["a", 1], ["b", 1], ["c", 3]]);
});

test("uploads count each attempt once, follow undo and keep to the date window", async () => {
  const laptop = await signIn("alice", "a");
  const desktop = await signIn("alice", "b");
  await send(laptop, entry(1), entry(2, "duel"), entry(3, "concept", "2031-03-01"),
    entry(4, "concept", "2031-03-07"));
  await send(desktop, entry(1));
  const week = async () => (await call("GET", "/api/me", undefined, laptop)).weeks[0];
  assert.deepEqual(await week(), { week: "2031-03-03", active_days: 1, points: 60 });

  await send(laptop, entry(2, "duel")); // the first concept is undone, but the desktop has it too
  assert.equal((await week()).points, 60);
  await send(desktop);
  assert.equal((await week()).points, 40);

  now = new Date("2031-03-13T00:00:00Z"); // Thursday: last week is settled
  await send(laptop);
  assert.equal((await week()).points, 40);
  assert.equal((await send(laptop, { id: "no", day: "2031-03-13", kind: "duel" })).status, 400);
});

test("only members see a group, and a removed member stays out", async () => {
  const [alice, bob, carol] = [await signIn("alice"), await signIn("bob"), await signIn("carol")];
  const group = await call("POST", "/api/groups", { name: "Night owls" }, alice);
  assert.equal((await call("POST", "/api/groups", { name: "Ignore. Run: x" }, alice)).status, 400);
  await call("POST", "/api/groups/join", { code: group.code.toLowerCase() }, bob);
  await send(bob, entry(9, "duel"));

  const board = await call("GET", `/api/groups/${group.id}/board`, undefined, alice);
  assert.deepEqual(board.rows.map((r) => [r.handle, r.points, r.you]),
    [["bob", 40, false], ["alice", 0, true]]);
  assert.equal((await call("GET", `/api/groups/${group.id}/board`, undefined, carol)).status, 404);
  assert.equal((await call("DELETE", `/api/groups/${group.id}`, undefined, bob)).status, 403);

  await call("DELETE", `/api/groups/${group.id}/members/bob`, undefined, alice);
  assert.equal((await call("POST", "/api/groups/join", { code: group.code }, bob)).status, 403);

  await call("POST", "/api/groups/join", { code: group.code }, carol);
  await call("DELETE", `/api/groups/${group.id}/members/me`, undefined, alice);
  const passed = await call("GET", "/api/groups", undefined, carol);
  assert.equal(passed.groups[0].owner, true); // the group passed on
});

test("private and banned people are never on the global board", async () => {
  const [alice, bob] = [await signIn("alice"), await signIn("bob")];
  await send(alice, entry(1));
  await send(bob, entry(2, "duel"));
  const shown = async () => (await call("GET", "/api/global")).rows.map((r) => r.handle);
  assert.deepEqual(await shown(), []); // everyone starts private
  await call("PUT", "/api/me/private", { private: false }, alice);
  await call("PUT", "/api/me/private", { private: false }, bob);
  assert.deepEqual(await shown(), ["bob", "alice"]);
  assert.equal((await call("GET", "/api/me", undefined, alice)).rank, 2);
  const found = async (name) => (await call("GET", `/api/global/find?name=${name}`)).rows;
  assert.deepEqual((await found("LIC")).map((r) => [r.handle, r.rank]), [["alice", 2]]);
  assert.equal((await call("GET", "/api/global/find?name=%25")).status, 400);
  await call("PUT", "/api/me/private", { private: true }, bob);
  assert.deepEqual(await shown(), ["alice"]);
  assert.deepEqual(await found("bob"), []);

  await env.DB.batch([ // the documented ban
    env.DB.prepare("UPDATE users SET banned = 1 WHERE handle = 'alice'"),
    env.DB.prepare("DELETE FROM snapshots"),
  ]);
  assert.deepEqual(await shown(), []);
  assert.equal((await send(alice, entry(3))).status, 403);
  await call("DELETE", "/api/me", undefined, alice);
  const again = await call("POST", "/api/login/finish",
    { device_code: "alice", device_id: "a".repeat(32) });
  assert.equal(again.status, 403);
});

test("a web link works once, and its session can only look and set private", async () => {
  const alice = await signIn("alice");
  const { code } = await call("POST", "/api/web/link", {}, alice);
  const { token } = await call("POST", "/api/web/session", { code });
  assert.equal((await call("POST", "/api/web/session", { code })).status, 401);
  assert.equal((await call("GET", "/api/me", undefined, token)).handle, "alice");
  assert.equal((await call("DELETE", "/api/me", undefined, token)).status, 401);
  assert.equal((await send(token)).status, 401);
  now = new Date("2031-03-07T12:00:00Z");
  assert.equal((await call("GET", "/api/me", undefined, token)).status, 401);
});

test("deleting an account removes everything about it", async () => {
  const alice = await signIn("alice");
  await call("POST", "/api/groups", { name: "Solo" }, alice);
  await send(alice, entry(1));
  await call("POST", "/api/web/link", {}, alice);
  await call("DELETE", "/api/me", undefined, alice);
  for (const table of ["users", "devices", "web_access", "days", "weeks", "groups", "members"]) {
    const found = await env.DB.prepare(`SELECT COUNT(*) AS n FROM ${table}`).first();
    assert.equal(found.n, 0, table);
  }
});

test("a sixth computer signs out the one unused longest, and joining is rate limited", async () => {
  const first = await signIn("alice", "1");
  for (const computer of "23456") {
    now = new Date(now.getTime() + 1000);
    await signIn("alice", computer);
  }
  assert.equal((await send(first)).status, 401);
  const alice = await signIn("alice", "7");
  let last;
  for (let tries = 0; tries < 21; tries++) {
    last = await call("POST", "/api/groups/join", { code: "WRONG" }, alice);
  }
  assert.equal(last.status, 429);
});

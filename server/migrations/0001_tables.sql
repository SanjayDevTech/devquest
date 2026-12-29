CREATE TABLE users (
    id INTEGER PRIMARY KEY, github_id INTEGER NOT NULL UNIQUE, handle TEXT NOT NULL,
    created_at TEXT NOT NULL, banned INTEGER NOT NULL DEFAULT 0,
    private INTEGER NOT NULL DEFAULT 1, rank INTEGER, rank_at TEXT);
CREATE TABLE devices (
    user_id INTEGER NOT NULL, device_id TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL, last_sync_at TEXT, PRIMARY KEY (user_id, device_id));
-- One-time links to the website, and the sessions they start.
CREATE TABLE web_access (
    hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, kind TEXT NOT NULL,
    expires_at TEXT NOT NULL);
-- What each computer uploaded for a day: JSON [[attempt id, kind]].
CREATE TABLE days (
    user_id INTEGER NOT NULL, device_id TEXT NOT NULL, day TEXT NOT NULL,
    entries TEXT NOT NULL, PRIMARY KEY (user_id, device_id, day));
CREATE INDEX days_by_date ON days (user_id, day);
-- Worked out on each upload, so boards never re-score.
CREATE TABLE weeks (
    user_id INTEGER NOT NULL, week TEXT NOT NULL, active_days INTEGER NOT NULL,
    points INTEGER NOT NULL, PRIMARY KEY (user_id, week));
CREATE INDEX weeks_by_week ON weeks (week, active_days, points);
CREATE TABLE groups (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, code TEXT NOT NULL UNIQUE,
    owner_id INTEGER NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE members (
    group_id INTEGER NOT NULL, user_id INTEGER NOT NULL, joined_at TEXT NOT NULL,
    removed_at TEXT, PRIMARY KEY (group_id, user_id));
CREATE INDEX members_by_user ON members (user_id);
-- The public top 100, kept for a few minutes.
CREATE TABLE snapshots (week TEXT PRIMARY KEY, made_at TEXT NOT NULL, body TEXT NOT NULL);
-- Rate limits: how often something was done in the current window.
CREATE TABLE limits (key TEXT PRIMARY KEY, count INTEGER NOT NULL, expires_at TEXT NOT NULL);

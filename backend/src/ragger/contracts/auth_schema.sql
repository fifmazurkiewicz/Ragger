-- AUTH-01 (R3): groups + API keys. users/memberships come in R4.
-- IF NOT EXISTS: two processes (server, CLI) may migrate concurrently.
CREATE TABLE IF NOT EXISTS groups (
 group_id TEXT PRIMARY KEY NOT NULL CHECK(length(group_id)>0),
 name TEXT NOT NULL UNIQUE CHECK(length(trim(name))>0),
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS api_keys (
 key_id TEXT PRIMARY KEY NOT NULL CHECK(length(key_id)=16 AND key_id NOT GLOB '*[^0-9a-f]*'),
 app_name TEXT NOT NULL CHECK(length(trim(app_name))>0),
 key_hash TEXT NOT NULL UNIQUE CHECK(length(key_hash)=64 AND key_hash NOT GLOB '*[^0-9a-f]*'),
 scopes TEXT NOT NULL CHECK(json_valid(scopes) AND json_type(scopes)='array' AND json_array_length(scopes)>0),
 rate_limit_per_minute INTEGER NOT NULL CHECK(rate_limit_per_minute>0),
 created_at TEXT NOT NULL,
 revoked_at TEXT,
 rotated_from TEXT REFERENCES api_keys(key_id) ON DELETE RESTRICT
);
CREATE TABLE IF NOT EXISTS api_key_groups (
 key_id TEXT NOT NULL REFERENCES api_keys(key_id) ON DELETE CASCADE,
 group_id TEXT NOT NULL REFERENCES groups(group_id) ON DELETE RESTRICT,
 PRIMARY KEY (key_id, group_id)
);
CREATE INDEX IF NOT EXISTS api_key_groups_group ON api_key_groups(group_id);

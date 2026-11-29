-- Faza B: durable application ACL, preserving existing key-specific grants.
CREATE TABLE IF NOT EXISTS applications (
 app_name TEXT PRIMARY KEY NOT NULL CHECK(length(trim(app_name))>0)
);
CREATE TABLE IF NOT EXISTS application_groups (
 app_name TEXT NOT NULL REFERENCES applications(app_name) ON DELETE CASCADE,
 group_id TEXT NOT NULL REFERENCES groups(group_id) ON DELETE RESTRICT,
 PRIMARY KEY (app_name, group_id)
);
INSERT OR IGNORE INTO applications SELECT DISTINCT app_name FROM api_keys;
INSERT OR IGNORE INTO application_groups
 SELECT k.app_name, g.group_id FROM api_keys k
 JOIN api_key_groups g ON g.key_id=k.key_id;

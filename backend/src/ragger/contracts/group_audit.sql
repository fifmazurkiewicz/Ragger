CREATE TABLE IF NOT EXISTS group_audit (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 at TEXT NOT NULL,
 event TEXT NOT NULL CHECK(event IN ('group_created','group_deleted')),
 group_id TEXT NOT NULL,
 name TEXT NOT NULL,
 actor TEXT NOT NULL,
 key_id TEXT
);
CREATE INDEX IF NOT EXISTS group_audit_group ON group_audit(group_id, id);

-- RG-CLIENT-IDENTITY: key lifecycle audit trail (expires_at is added in migrations.py).
-- Never stores key material, hashes or request content.
CREATE TABLE IF NOT EXISTS api_key_audit (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 at TEXT NOT NULL,
 event TEXT NOT NULL CHECK(event IN ('key_created','key_rotated','key_revoked','key_groups_changed')),
 key_id TEXT NOT NULL,
 app_name TEXT NOT NULL,
 actor TEXT NOT NULL,
 detail TEXT NOT NULL DEFAULT '{}' CHECK(json_valid(detail))
);
CREATE INDEX IF NOT EXISTS api_key_audit_app ON api_key_audit(app_name, id);

-- D-148: sesje „Analizuj i reindeksuj” (dialog, plan, pozycje przeglądu). IF NOT EXISTS: serwer i CLI migrują równolegle.
CREATE TABLE IF NOT EXISTS ar_sessions (
 session_id TEXT PRIMARY KEY NOT NULL,
 group_id TEXT NOT NULL REFERENCES groups(group_id) ON DELETE CASCADE,
 doc_id TEXT,
 state TEXT NOT NULL,
 failure_code TEXT,
 failure_message TEXT,
 max_cost_usd REAL NOT NULL CHECK(max_cost_usd>0),
 spent_usd REAL NOT NULL DEFAULT 0,
 model TEXT NOT NULL,
 verifier_model TEXT NOT NULL,
 documents TEXT NOT NULL CHECK(json_valid(documents)),
 report TEXT,
 progress TEXT,
 created_by TEXT NOT NULL,
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL,
 published_at TEXT,
 rolled_back_at TEXT
);
CREATE INDEX IF NOT EXISTS ar_sessions_group ON ar_sessions(group_id, created_at);
CREATE TABLE IF NOT EXISTS ar_messages (
 message_id TEXT PRIMARY KEY NOT NULL,
 session_id TEXT NOT NULL REFERENCES ar_sessions(session_id) ON DELETE CASCADE,
 seq INTEGER NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('assistant','user','system')),
 content TEXT NOT NULL,
 questions TEXT,
 answers TEXT,
 proposals TEXT,
 request_plan INTEGER NOT NULL DEFAULT 0,
 created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ar_messages_session ON ar_messages(session_id, seq);
CREATE TABLE IF NOT EXISTS ar_plans (
 plan_id TEXT PRIMARY KEY NOT NULL,
 session_id TEXT NOT NULL REFERENCES ar_sessions(session_id) ON DELETE CASCADE,
 version INTEGER NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('draft','approved','superseded')),
 summary TEXT NOT NULL DEFAULT '',
 operations TEXT NOT NULL CHECK(json_valid(operations)),
 estimate TEXT NOT NULL CHECK(json_valid(estimate)),
 approved_at TEXT,
 approved_by TEXT,
 created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ar_plans_session ON ar_plans(session_id, version);
CREATE TABLE IF NOT EXISTS ar_items (
 item_id TEXT PRIMARY KEY NOT NULL,
 session_id TEXT NOT NULL REFERENCES ar_sessions(session_id) ON DELETE CASCADE,
 seq INTEGER NOT NULL,
 kind TEXT NOT NULL,
 title TEXT,
 text TEXT NOT NULL,
 original_text TEXT,
 product TEXT,
 doc_type TEXT,
 doc_id TEXT NOT NULL,
 page INTEGER,
 source TEXT NOT NULL CHECK(json_valid(source)),
 chunk_id TEXT NOT NULL,
 verification TEXT NOT NULL CHECK(json_valid(verification)),
 flagged INTEGER NOT NULL DEFAULT 0,
 status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','accepted','rejected','regenerating')),
 revision INTEGER NOT NULL DEFAULT 1,
 edited INTEGER NOT NULL DEFAULT 0,
 comments TEXT NOT NULL DEFAULT '[]',
 updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ar_items_session ON ar_items(session_id, seq);
CREATE TABLE IF NOT EXISTS ar_changes (
 seq INTEGER PRIMARY KEY AUTOINCREMENT,
 session_id TEXT NOT NULL REFERENCES ar_sessions(session_id) ON DELETE CASCADE,
 type TEXT NOT NULL,
 item_id TEXT,
 revision INTEGER,
 actor TEXT NOT NULL,
 undo INTEGER NOT NULL DEFAULT 0,
 undone INTEGER NOT NULL DEFAULT 0,
 payload TEXT NOT NULL CHECK(json_valid(payload)),
 before TEXT,
 created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ar_changes_session ON ar_changes(session_id, seq);

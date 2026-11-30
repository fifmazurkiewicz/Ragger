-- API-09: persisted conversations (owner-scoped); deleting a conversation deletes turns.
CREATE TABLE IF NOT EXISTS conversations (
 conversation_id TEXT PRIMARY KEY NOT NULL,
 owner_key TEXT NOT NULL CHECK(length(trim(owner_key))>0),
 title TEXT NOT NULL CHECK(length(title)>0),
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS conversations_owner ON conversations(owner_key, updated_at);
CREATE TABLE IF NOT EXISTS conversation_turns (
 conversation_id TEXT NOT NULL REFERENCES conversations(conversation_id) ON DELETE CASCADE,
 seq INTEGER NOT NULL CHECK(seq>0),
 question TEXT NOT NULL,
 answer TEXT NOT NULL,
 abstain INTEGER NOT NULL CHECK(abstain IN (0,1)),
 trace_id TEXT,
 created_at TEXT NOT NULL,
 PRIMARY KEY (conversation_id, seq)
);

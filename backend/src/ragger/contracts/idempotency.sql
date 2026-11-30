-- API-03: Idempotency-Key for POST /v1/documents (owner-scoped, expires after 24 h).
CREATE TABLE IF NOT EXISTS idempotency_keys (
 owner_key TEXT NOT NULL CHECK(length(trim(owner_key))>0),
 idem_key TEXT NOT NULL CHECK(length(idem_key) BETWEEN 1 AND 255),
 fingerprint TEXT NOT NULL CHECK(length(fingerprint)=64),
 response TEXT NOT NULL CHECK(json_valid(response)),
 created_at TEXT NOT NULL,
 PRIMARY KEY (owner_key, idem_key)
);

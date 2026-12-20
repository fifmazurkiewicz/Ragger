-- RG-rate-limits-quotas: dzienne zużycie kosztu per klucz (UTC). Tylko liczby: bez treści zapytań.
CREATE TABLE IF NOT EXISTS key_usage (
 key_id TEXT NOT NULL,
 day TEXT NOT NULL,
 cost_usd REAL NOT NULL DEFAULT 0,
 requests INTEGER NOT NULL DEFAULT 0,
 PRIMARY KEY (key_id, day)
);

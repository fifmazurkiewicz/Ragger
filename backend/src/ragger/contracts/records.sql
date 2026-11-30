-- API-06: records indexed without a file; external_id -> document (per owner).
CREATE TABLE IF NOT EXISTS record_keys (
 owner_id TEXT NOT NULL CHECK(length(trim(owner_id))>0),
 external_id TEXT NOT NULL CHECK(length(trim(external_id))>0),
 doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
 PRIMARY KEY (owner_id, external_id)
);

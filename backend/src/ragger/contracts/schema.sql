PRAGMA foreign_keys = ON;
CREATE TABLE documents (
 doc_id TEXT PRIMARY KEY NOT NULL,
 filename TEXT NOT NULL CHECK(length(filename)>0 AND instr(filename,'/')=0 AND instr(filename,char(92))=0),
 title TEXT NOT NULL CHECK(length(title)>0),
 content_hash TEXT NOT NULL CHECK(length(content_hash)=64 AND content_hash NOT GLOB '*[^0-9a-f]*'),
 owner_id TEXT NOT NULL CHECK(length(trim(owner_id))>0),
 group_ids TEXT NOT NULL CHECK(json_valid(group_ids) AND json_type(group_ids)='array'),
 storage_key TEXT NOT NULL UNIQUE CHECK(length(storage_key)>0 AND substr(storage_key,1,1)<>'/' AND instr(storage_key,'..')=0 AND instr(storage_key,char(92))=0),
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL
);
CREATE TABLE ingest_jobs (
 job_id TEXT PRIMARY KEY NOT NULL,
 batch_id TEXT NOT NULL,
 doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE RESTRICT,
 status TEXT NOT NULL CHECK(status IN ('queued','parsing','chunking','indexing','completed','failed')),
 chunks_count INTEGER NOT NULL DEFAULT 0 CHECK(chunks_count>=0),
 error_code TEXT,
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL,
 CHECK ((status='failed' AND error_code IS NOT NULL AND length(error_code)>0) OR (status<>'failed' AND error_code IS NULL))
);
CREATE INDEX documents_owner ON documents(owner_id);
CREATE INDEX jobs_document ON ingest_jobs(doc_id);
CREATE INDEX jobs_batch ON ingest_jobs(batch_id);
CREATE INDEX jobs_status ON ingest_jobs(status);

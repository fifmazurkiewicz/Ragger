ALTER TABLE documents ADD COLUMN deleted_at TEXT CHECK(
  deleted_at IS NULL OR length(deleted_at) > 0
);
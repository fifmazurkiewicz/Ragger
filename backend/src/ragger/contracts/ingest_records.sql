ALTER TABLE documents ADD COLUMN external_id TEXT CHECK(
  external_id IS NULL OR (
    length(trim(external_id)) > 0
    AND instr(external_id, '/') = 0
    AND instr(external_id, char(92)) = 0
  )
);
CREATE UNIQUE INDEX IF NOT EXISTS documents_owner_external_id
 ON documents(owner_id, external_id)
 WHERE external_id IS NOT NULL;
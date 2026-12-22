-- D-140: Drex Max removed; drop its dead prompt override, keep all other rows.
BEGIN IMMEDIATE;
CREATE TABLE prompt_overrides_new (
  name TEXT PRIMARY KEY NOT NULL CHECK(
    name IN ('answer', 'query_rewrite', 'query_normalize', 'decompose')
  ),
  body TEXT NOT NULL CHECK(length(trim(body)) > 0),
  updated_at TEXT NOT NULL
);
INSERT INTO prompt_overrides_new (name, body, updated_at)
  SELECT name, body, updated_at FROM prompt_overrides WHERE name <> 'drex_noul';
DROP TABLE prompt_overrides;
ALTER TABLE prompt_overrides_new RENAME TO prompt_overrides;
COMMIT;

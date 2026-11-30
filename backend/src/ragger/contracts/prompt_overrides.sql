-- Prompt body overrides (Admin UI). Repo files under prompts/ remain the default.
CREATE TABLE IF NOT EXISTS prompt_overrides (
  name TEXT PRIMARY KEY NOT NULL CHECK(
    name IN ('answer', 'query_rewrite', 'decompose', 'drex_noul')
  ),
  body TEXT NOT NULL CHECK(length(trim(body)) > 0),
  updated_at TEXT NOT NULL
);

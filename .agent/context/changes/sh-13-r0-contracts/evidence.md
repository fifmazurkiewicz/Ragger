# Dowody

- git pull: PASS (Already up to date), feat/r0-search.
- Graft: FAIL narzędzia (Permission denied poza sandboxem); focused rg fallback.
- Self-review specyfikacji: sprawdzono pokrycie sześciu punktów zadania,
  rozdzielenie R0/R3/R5, nazwy i semantykę pól; propozycje nie są implementacją.
- Brak testów/lintów backendu: nie zmieniono kodu; dokumentacja do akceptacji.

## Wykonanie

RED: pytest test_contracts.py przed modelem: ModuleNotFoundError.
GREEN: 20 pytest PASS, ruff check/format PASS, mypy src PASS.
Regresje: invalid_chunk_rejected — złe metadane/ACL; chunk_json_roundtrip — format
wire; fake_retry_and_failure — retry/no-op/error; sqlite — FK/status;
qdrant — named vectors i ACL indexes; job_failure — terminal/error i allowlist;
openapi — dryf schema/$ref/mixed batch; document — path/ACL/timestamp;
sse_examples — ramki/terminal/JSON. Każda asercja przestaje przechodzić po
usunięciu odpowiedniej walidacji lub zmianie wymaganych pól kontraktu.
Runtime ACL i ingest pozostają poza zakresem; brak dowodu produkcyjnego.

CI: https://github.com/fifmazurkiewicz/Ragger/actions/runs/46236245671 success, b1e17bc.
Build wheel/sdist PASS. Deliberate-break: wyłączenie page_end guard => pytest exit 1; przywrócono, 20 PASS.

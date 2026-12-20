# Changelog kontraktu `/v1`

Każda zmiana `docs/api/v1-baseline.json` wymaga nowego wpisu tutaj i podbicia `info.version` w
`search.openapi.yaml` (strażnik: `backend/tests/test_contract_governance.py`). Najnowszy wpis jest na górze
i zawiera znacznik `baseline: <12 znaków sha256>` aktualnej migawki.

## 1.2.0 — 2026-12-20
baseline: f9c791f284d0
- Zgodne wstecz: osobny `POST /mcp` udostępnia narzędzia `search` i `answer`
  z istniejącym Bearer read-scope i ACL; kontrakt odpowiedzi `/v1` pozostaje bez zmian.

## 1.1.0 — 2026-12-20
baseline: f9c791f284d0
- Zgodne wstecz: `scope.metadata` pozwala zawęzić wyszukiwanie do dozwolonych metadanych
  dokumentu; filtr nie rozszerza uprawnień ACL.

## 1.0.2 — 2026-12-20
baseline: 9a68952d0a00
- Zgodne wstecz (RG-CITATION-SCHEMA): `Fragment.content_hash` oraz w źródłach `answer` pola `page_end`, `section`,
  `content_hash` — tylko dodane pola odpowiedzi. Katalog błędów (RG-ERROR-CONTRACT) nie zmienia kodów już
  zwracanych klientom; dodaje `trace_id`/`Retry-After` do błędów autoryzacji.

## 1.0.1 — 2026-12-19
baseline: 83391f516b6b
- Zgodne wstecz: migawka kontraktu uwzględnia pole `title` (wcześniej było pomijane jako adnotacja,
  więc jego usunięcie nie byłoby wykryte). Kontrakt dla klientów bez zmian.

## 1.0.0 — 2026-12-19
- Zamrożenie `/v1`: `POST /v1/search`, `POST /v1/answer`, `GET /v1/chunks/{chunk_id}` (RG-contract-v1).

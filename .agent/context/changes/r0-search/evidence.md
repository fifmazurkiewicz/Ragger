# Dowody R0 search

Krok 0: git show 8ba0bad potwierdza tylko .gitleaks.toml (7 linii); cherry-pick 3d837fe.

## Krok 1
Red: test_other_owner_cannot_replace_existing_chunk DID NOT RAISE; test_dictionary_epoch_must_match_collection brak identity. Green: 61 PASS real Qdrant, mypy PASS. Red przed poprawką równocześnie dowodzi wykrywania usunięcia zabezpieczeń.

| Test | Zachowanie | Regresja / zmiana powodująca błąd |
|---|---|---|
| other_owner_cannot_replace_existing_chunk | odmowa + oryginał widoczny tylko alice | usunięcie owner guard |
| dictionary_epoch_must_match_collection | restart działa, podmieniony/pusty słownik odrzucony, marker niewidoczny w search | usunięcie porównania epoki |

Ograniczenie R0: jeden writer backendu; lock chroni check/upsert w instancji. Wieloprocesowy zapis wymaga warunkowego zapisu lub owner-scoped storage ID przed wdrożeniem multi-user.

## IDX-03
Red: brak ragger.search. Green: 63 PASS, obie listy top50 z 60 własnymi, 1 współdzielonym i 70 obcymi punktami. Pusty scope foreign doc daje zero; brak identity odrzucony przed providerem. Brak embeddingu pozostawia BM25 i tylko embedding_unavailable. Qdrant błędy są sanitizowane. Test startup ma teraz własną losową kolekcję — poprzednio zostawiał kolekcję z efemerycznym testowym słownikiem, poprawna blokada epoki ujawniła brak izolacji między uruchomieniami testu.

| Test | Zachowanie | Regresja |
|---|---|---|
| top50_acl_and_embedding_fallback[False/True] | ACL przed limit50, fallback i scope | brak filtra, limit20, brak fallback |

## IDX-04
Red: brak fuse. Green: 2/2 focused PASS, lint/mypy PASS. Deliberate break k=61: oba testy FAIL, przywrócono k=60.

| Test | Zachowanie | Regresja |
|---|---|---|
| rrf_literal_oracle_positions_and_deterministic_ties | literalny wynik k60, obie pozycje i raw scores, stabilne remisy, empty | zmiana k/wag/rank base, zgubiona pozycja |
| rrf_keeps_only_best30 | dokładnie 30 z 50 kandydatów | brak limitu / zła kolejność |

## IDX-07
Red: stage_trace nie istnieje. Green: 3 focused tests PASS, lint/mypy PASS.
| Test | Zachowanie | Regresja |
|---|---|---|
| debug_trace_has_all_candidates_positions_without_content | wszystkie listy i pozycje, null P, empty trace, brak tekstu | utrata listy lub payload tekstowy w trace |

Ślad jest obiektem request-local, emitowanym wyłącznie opt-in debug. QA-01 Langfuse pozostaje osobnym zadaniem; żadnej nowej telemetrii ani zapisu treści do logów.

## API-11
Red: brak search_api. Green: 90 PASS z prawdziwym Qdrant; ruff check, format, mypy src, uv build PASS. Helper secret_leak.py przeniesiony byte-for-byte z origin/feat/r0-qa24 (bez zmian cudzej gałęzi). Żadnych płatnych żądań. FastAPI StreamingResponse sprawdzony w oficjalnej dokumentacji: https://fastapi.tiangolo.com/advanced/custom-response/ .

| Test | Zachowanie | Regresja |
|---|---|---|
| search_json_sse_acl_scope_and_debug[False/True] | ingest tekstu przez TextChunkIndexer → real Qdrant → API, obce 70 punktów wykluczone, współdzielone widoczne, scope, debug, JSON/SSE, fallback | pominięcie ACL/ranków, zła serializacja, brak fallback |
| accept_negotiation | JSON domyślny, SSE, q=0 i 406 | proste substring matching akceptuje wykluczony typ |
| search_error_and_forbidden_log_never_leak_secrets[retrieval/result × JSON/SSE] | safe terminal error przed/po stage, 403 przed streamem, dokładna allowlista logu, helper QA24 log/stdout/HTTP/SSE | ujawnienie exception/traceback, result po error, query w logu |
| search_rejects_invalid_input | długości, top_k, history, brak tożsamości w body | brak walidacji granicy |
| validation_error_does_not_echo_secret | błędne pole/sekret nie odbite w 400 | domyślny FastAPI input echo |
| runtime_matches_search_contract_required_fields_and_bounds | wymagane pola i limity kontraktu + media/statusy runtime | drift required/limit/status |

Pełna równość OpenAPI (semantyka wszystkich pól) pozostaje API-01, test R0 obejmuje wymagane pola, limity i statusy. R0 history świadomie bez rewrite. Sentry/QA-01 to istniejące luki gotowości, nie włączono telemetryki.

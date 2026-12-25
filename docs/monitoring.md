# Monitoring błędów (Sentry) — RG-sentry-monitoring

**Domyślnie wyłączony.** Włącza go wyłącznie niepusty `SENTRY_DSN` ustawiony przez właściciela w lokalnym
środowisku (nie w repo; `.env` nie jest czytany ani commitowany). Opcjonalnie `SENTRY_ENVIRONMENT`,
`SENTRY_RELEASE`. Brak DSN w produkcji pozostaje widoczną luką gotowości produkcyjnej (OPS-01).

## Co wysyłamy (allowlista)
Typ i moduł wyjątku, ramki stosu (moduł, funkcja, numer linii, `in_app`), poziom, znacznik czasu,
`event_id`, środowisko, wydanie.

## Czego nie wysyłamy
Treść zapytań i dokumentów, komunikaty wyjątków (mogą zawierać dane), zmienne lokalne, żądania i odpowiedzi,
nagłówki i ciasteczka, ścieżki bezwzględne, breadcrumbs, dane użytkownika, logi. Tracing, profiling, replay
i forwarding logów są wyłączone. `before_send` (`ragger.monitoring.scrub_event`) buduje zdarzenie od zera z
dozwolonych pól i przy błędzie odrzuca je w całości.

Awaria inicjalizacji lub wysyłki nie przerywa działania usługi. Klucze SDK (DSN), tokeny CI i OAuth MCP są
rozłączne; tokeny CI nigdy w przeglądarce ani w repo. Przed włączeniem ingestii w środowisku właściciel
weryfikuje wychodzące zdarzenie na danych syntetycznych (test `test_monitoring.py` robi to na atrapie transportu).

# Langfuse (ślady Search/Answer)

Włączony tylko przy obu kluczach `LANGFUSE_PUBLIC_KEY` i `LANGFUSE_SECRET_KEY`; bez nich nic nie jest
wysyłane, a API działa bez zmian. Transport: OTLP/HTTP (`/api/public/otel/v1/traces`); stare
`/api/public/ingestion` Langfuse Cloud wyłączył 2026-11-16.

**Pełna treść (D-138, środowisko nieprodukcyjne).** Trace i spany mają wypełnione Input/Output: pytania i historię,
przepisane zapytania, fragmenty (tekst, tytuł, strona, score), prompty, pytania i odpowiedzi modeli decyzyjnych,
odpowiedź LLM, a do tego nazwy etapów, czasy, model, tokeny i koszt. Gemini Decisions zwraca score P(tak), nie
opisowe uzasadnienie.

**Span `embedding`.** Embedding zapytania w `/v1/search` i `/v1/simplybot/search` ma własny span (rodzeństwo `knn`,
czasowo w jego środku), więc czas modelu nie jest wliczany do czasu zapytania do Qdranta. Metadane: `model`,
`duration_ms`, `cache_hit` (cache LRU zapytań; pole pomijane, gdy embedder nie zna cache). Bez treści zapytania.
Tylko obserwowalność, zachowanie bez zmian.

**Filtry:** `session.id` = `X-Session-Id`, inaczej `X-Conversation-Id` albo `conversation_id` z body;
`user.id` = `X-User-Id`; metadane `request_id` (`X-Request-Id`), `conversation_id`, `app_name`; tag `app:<app_name>`
z klucza API. Nagłówki spoza wzorca `[A-Za-z0-9._:@-]{1,128}` są ignorowane.

**Nigdy:** nagłówki autoryzacji i ciasteczka (nie są czytane do śladu); skonfigurowane sekrety oraz ciągi
wyglądające na klucz (`rgr_…`, `sk-…`, `Bearer …`) są zastępowane `[REDACTED]` także w treści.
Awaria wysyłki daje tylko log `langfuse_unavailable`.

**Warunek ponownej oceny:** wdrożenie produkcyjne albo dane prawdziwych klientów. Sentry (wyżej) się nie zmienia.

Osobno od śladów: `ragger-bench sync`/`run` (uruchamiane ręcznie przez właściciela) publikują zestaw golden
(pytania, oczekiwane dowody i odpowiedzi) jako dataset i eksperymenty.

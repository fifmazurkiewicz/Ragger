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

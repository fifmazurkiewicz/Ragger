# Konsola logów — RG-admin-log-stream

## Dostęp

Sesja admina (cookie) albo klucz API ze scope `logs`. Klucz `logs` widzi logi **wszystkich** aplikacji,
dawaj go tylko konsoli operatora (np. bot-core SimplyBota w roli admina).

```bash
ragger-admin key create --app simplybot-console --group <slug> --scope logs
```

albo dla klucza z `.env`: `RAGGER_API_KEY_SCOPES=read,write,logs`.

## Użycie

```bash
curl -H "Authorization: Bearer $RAGGER_API_KEY" \
  "http://127.0.0.1:8000/v1/admin/logs?level=WARNING&conversation_id=conv-7&limit=100"
curl -N -H "Authorization: Bearer $RAGGER_API_KEY" http://127.0.0.1:8000/v1/admin/logs/stream
```

Filtry: `level` (minimum), `since` (ISO ze strefą), `request_id`, `conversation_id`, `q`. Strumień to SSE
(`event: log`, `id` = `seq`); po 300 s się kończy, klient łączy się ponownie z `Last-Event-ID`. Przy ponownym
połączeniu klucz jest sprawdzany od nowa. `EventSource` w przeglądarce nie wysyła nagłówka Bearer — konsola
SimplyBota powinna pobierać strumień po stronie bot-core.

## Konsola SimplyBota (zakładka Ragger)

bot-core (`log_sources.py`, SimplyBot PR #275) odpytuje `GET /v1/admin/logs` co 2 s tym samym kluczem co
wyszukiwanie, z parametrami `level`, `q`, `conversation_id`, `request_id`, `limit` i czyta `items`. Wystarczy
dodać scope: `RAGGER_API_KEY_SCOPES=read,write,groups,logs` i zrestartować Raggera. Bez scope konsola pokazuje
„brak uprawnienia logs”. Uwaga: ten sam klucz widzi wtedy logi wszystkich aplikacji, razem z pytaniami.

Odczyty logów mają osobny limit (co najmniej 300/min na klucz) i nie podlegają dziennemu budżetowi kosztów.

## Co jest we wpisie

`seq`, `ts`, `level`, `logger`, `msg`, `request_id`, `conversation_id`, `app_name`, `route`; wpis `request`
ma `method`, `status`, `duration_ms`; wpis `search` ma `trace_id`, `stages` (ms), `degraded`, `results`.

Wpisy `search` i `answer` mają `query` (treść pytania, D-138); fragmentów dokumentów nie ma. Sekrety i ciągi wyglądające na klucz są
zastępowane `[REDACTED]`. `exception` może zawierać komunikat błędu biblioteki.

## Ograniczenia

- Bufor 5000 wpisów w pamięci procesu: znika po restarcie; przy kilku procesach każdy ma własny.
- Tylko loggery `ragger` i `uvicorn` (bez access logu i bibliotek).
- `RAGGER_LOG_FILE=true` dopisuje JSONL do `$RAGGER_DATA_DIR/logs/ragger.jsonl` (5 kopii po 10 MB);
  endpointy czytają tylko bufor.

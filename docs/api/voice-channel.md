# Kanał głosowy: `/v1/search` i `/v1/answer` (F3, cienki kontrakt)

Dla klienta głosowego (SimplyBot, webhook voicebota, przyszły głos w UI Raggera).
Ragger **nie** wywołuje ElevenLabs ani innego STT/TTS: przyjmuje tekst tury i oddaje
tekst do odczytu plus źródła. Synteza mowy, „chwileczkę” i przerywanie są po stronie
klienta. Pola poniżej są addytywne w `/v1` (ADR 0001); kanoniczny kontrakt
`/v1/search` to [`search.openapi.yaml`](search.openapi.yaml).

## Uwierzytelnienie i grupa

- `Authorization: Bearer <klucz API aplikacji>` (D-12). Klucz widzi tylko grupy, do
  których przypisał go admin — reguła w [`docs/acl.md`](../acl.md).
- Bez `scope` przeszukiwane są wszystkie grupy klucza. Aby zawęzić turę do jednej
  bazy wiedzy, klient wysyła `"scope": {"group_ids": ["<slug grupy>"]}`.
- Grupa spoza klucza → **403 `forbidden_group`** przed retrievalem, LLM i startem SSE
  (bez częściowej odpowiedzi). Brak/zły klucz → 401. Klient głosowy mówi wtedy
  komunikat techniczny, nie „nie wiem”.

## `/v1/search` — gdy aplikacja sama generuje odpowiedź (D-71)

Bez zmian: `{"query", "scope"?, "top_k"?, "history"?}`, JSON lub SSE. Cytat =
fragment `results[i]` z `chunk_id`, `doc_id`, `title`, `page`, `text`. Budżet p95
≤ 2 s (D-111).

## `/v1/answer` z `style: "voice"`

```json
{"query": "Ile kosztuje przelew SEPA?", "style": "voice",
 "scope": {"group_ids": ["simplybot"]}, "stream_tokens": true,
 "conversation_id": "…"}
```

- `style`: `text` (domyślnie, jak dotąd) albo `voice`. Inna wartość → 400.
- `voice` używa promptu `answer_voice` (`prompts/answer_voice.md`; wersja z
  Langfuse ma pierwszeństwo, w panelu admina **nie** jest edytowalny): najwyżej 2
  krótkie zdania, bez markdown. **Krótka odpowiedź jest poprawnym wynikiem.**
  Kontrakt JSON, walidacja cytatów i „Nie wiem.” bez zmian.
- Tura `voice` nie rozbija pytania złożonego (brak fan-outu RT-04) — odpowiada na
  całe pytanie jedną ścieżką.
- **Budżet tury** `ANSWER_VOICE_BUDGET_S` (domyślnie 6 s, maks. 30) liczony od
  wejścia żądania. Twardo ogranicza:
  - rewrite follow-upu — najwyżej ⅓ budżetu; po czasie pytanie idzie bez
    przepisania (bramka regułowa), odpowiedź nie jest przez to zdegradowana;
  - generowanie — po czasie wywołanie providera jest anulowane i ramka `answer`
    ma `degraded: ["answer_timeout"]`, `abstain: true`, `text: "Nie wiem."`,
    puste `sources`. Jeśli budżet zużył już retrieval, generowanie się nie zaczyna
    (ramka `fragments` jest wysłana, `answer` = `answer_timeout`).
- Czas wczytania rozmowy, routera (własny limit 2 s) i retrievalu (budżety etapów
  w ADR 0001) zużywa budżet, ale budżet ich **nie przerywa**; błąd retrievalu to
  nadal HTTP 503 przed SSE.
- Z `conversation_id` tura po `answer_timeout` zapisuje się jak abstencja
  („Nie wiem.”), tak samo jak przy `answer_unavailable`.
- `timings_ms` (`ttft_ms`, `ttlt_ms`, `total_ms`) liczone są od startu retrievalu,
  jak w stylu `text`.

### SSE i cytaty

`fragments → token* → answer → done` (jak `text`). Dla mowy:

- `token` (przy `stream_tokens: true`) to podgląd do wczesnego TTS; **nie jest
  zwalidowany**. Wiążąca jest ramka `answer`. Gdy `answer.degraded` niepuste albo
  `answer.text` różni się od wypowiedzianych tokenów, klient przerywa odczyt i
  mówi `answer.text` (albo własny komunikat dla `answer_timeout`).
- `answer.text` zawiera znaczniki `[n]`. Klient **usuwa je przed TTS**
  (np. regex `\s*\[\d+\]`). Źródło n to `answer.sources[]` z `citation == n`
  (`doc_id`, `title`, `page`, `chunk_id`); można je odczytać jako „według: <title>”
  albo pokazać w panelu. Serwer nigdy nie wstawia URL do tekstu.
- `answer.abstain: true` = brak podstaw albo pytanie doprecyzowujące w `text`.

| `answer.degraded` | Znaczenie dla głosu |
|---|---|
| `[]` | odpowiedź do odczytu |
| `answer_timeout` | budżet tury minął — powiedz „nie zdążyłem, spróbuj ponownie” |
| `answer_unavailable` | LLM niedostępny (klucz/HTTP) |
| `answer_invalid` | odpowiedź modelu odrzucona (format/cytaty) |

### G1–G3 (kontrakt klienta)

- **F4-REV-02 / G2:** UI i bot nie traktują podglądu `token` jako finalnej treści —
  zwłaszcza przy dopytaniu (clarify) bez kwot. Po `answer` klient pokazuje /
  mówi wyłącznie `answer.text`.
- **G3:** tura `style: voice` na tych samych pytaniach TOiPA co G1; panel odczytu
  w UI Raggera usuwa `[n]` przed Web Speech. Macierz:
  [`docs/eval/toipa-g3-matrix-ragger-voice.md`](../eval/toipa-g3-matrix-ragger-voice.md).
  Dopytania bez wariantów w głosie — follow-up promptu `answer_voice` (poza H0).

Testy: `backend/tests/test_answer_voice.py`.

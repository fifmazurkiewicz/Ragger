# Ragger

Samodzielny serwis RAG: przyjmuje PDF-y, a na pytanie zwraca właściwe fragmenty
z cytatami i odpowiedź opartą wyłącznie na nich albo jawne „nie wiem”. Wyszukiwanie
hybrydowe (AG-01 → BM25 ‖ kNN → RRF → decider Gemini Decisions → Cohere), wszystkie modele
przez OpenRouter. Jakość mierzymy benchmarkiem na golden secie, etap po etapie.
Lokalna pokazówka — wszystko nasłuchuje na 127.0.0.1.

## Stan (2026-12-21, `main` po fazach I/J i F1–F3)

- **Backend / UI / Docker / CI:** działający stos lokalny; warm-up i keepalive (#231);
  ustawienia lejka per zapytanie (#234, D-123); snapshot/alias Qdrant (#236, OPS-02).
- **Golden v1:** 94 zaakceptowane case'y PKO BP; bramka CI QA-17 (hit@5 ≥ 0,75,
  recall@5 ≥ 0,75, zatwierdzone); pełny bench QA-22 — właściciel.
- **AG-01:** normalizacja zawsze (µs); Haiku bez reasoning tylko voice lub po 0 trafieniach (#233, D-127 bez reindeksu „poza EOG”).
- **AG-02 / AG-03:** na `main` (#235, D-126) — opcjonalne `pipeline.agent.search_loop` / `verify_grounding`, domyślnie off.
- **Decider:** domyślnie Gemini Decisions (`google/gemini-decision-1`, D-132, #271; mediana etapu 311 ms zamiast 964 ms), Drex Max v2 (`nace-ai/drex-max-v2`) tylko jawnie przez `pipeline.decider="drex_max"`. Pola `drex*` usunięte z odpowiedzi `/v1` (D-136, #276) — zostały `gemini_decisions*`.
- **Kontrakt `/v1` 2.0.0 (zmiana łamiąca, D-136):** DOCX obok PDF w ingeście (D-134, #275); aplikacja zarządza własnymi grupami przez scope `groups` i `/v1/groups` (D-135, #274); zakres klucza z `.env` przez `RAGGER_API_KEY_SCOPES` (#277). W przeglądzie: daty `created_at`/`updated_at` i czytelny `title` dokumentu (kontrakt 2.1.0, #278).
- **Kontrakt `/v1` dla klientów (F1):** zamrożony kontrakt z migawką i `docs/api/CHANGELOG.md` (#242, #259), katalog błędów
  (#246), stałe pola cytatu (#247), klient z wieloma kluczami i audytem (#245), zapis rekordów per klucz (#255),
  izolacja klientów (#267), limity kosztu per klucz (#260), instrukcja podłączenia (#263).
- **Jakość i pomiary (F2):** kontekst pytań uzupełniających (#251), strona źródła odporna na powtarzające się linie (#256),
  span `query_rewrite` w Langfuse (#257), laboratorium eksperymentów: runner `ragger-bench lab` (#262) i ekran w UI (#268).
- **Gotowość (F3):** opt-in Sentry (#258, domyślnie wyłączony), CSP i testy XSS (#254).
- **Dodatkowo na `main`:** filtry po metadanych (#261), ranking po wartości (#264), katalog prywatny/grupowy (#252),
  stabilny test metadanych (#253), serwer MCP (#265). Pełny bench na golden-v1 (QA-22) — właściciel.

## Gdzie co jest

| Temat | Dokument |
|---|---|
| Uruchomienie (backend, frontend, bench, Docker) | [`docs/development.md`](docs/development.md), [`bench/README.md`](bench/README.md) |
| Plan i przyrosty, sprawy właściciela | [`docs/roadmap.md`](docs/roadmap.md), tablica [`docs/roadmap-kanban.html`](docs/roadmap-kanban.html) |
| Wizja i rejestr decyzji | [`docs/vision.md`](docs/vision.md), [`docs/open-questions.md`](docs/open-questions.md) |
| Pipeline, golden set, ewaluacja, Langfuse | [`docs/quality-vision.md`](docs/quality-vision.md) |
| Stack, granice serwisu, budżet latencji | [`docs/adr/0001-stack-and-service-boundaries.md`](docs/adr/0001-stack-and-service-boundaries.md) (zaakceptowana, D-112) |
| Kontrakt `/v1/search` (SimplyBot) | [`docs/api/search.openapi.yaml`](docs/api/search.openapi.yaml) |
| MCP `search` / `answer` | [`docs/api/mcp.md`](docs/api/mcp.md) |
| Odtwarzanie kolekcji Qdrant (alias) | [`docs/qdrant-restore.md`](docs/qdrant-restore.md) |
| API indeksowania | [`docs/ingest-api.md`](docs/ingest-api.md) |
| Podłączenie nowej aplikacji | [`docs/client-onboarding.md`](docs/client-onboarding.md) |
| Historia kontraktu `/v1`, błędy, wersjonowanie | [`docs/api/CHANGELOG.md`](docs/api/CHANGELOG.md), [`docs/api/errors.md`](docs/api/errors.md), [`docs/api/versioning.md`](docs/api/versioning.md) |
| Monitoring (Sentry opt-in) | [`docs/monitoring.md`](docs/monitoring.md) |
| Laboratorium eksperymentów | [`docs/eval/experiments-lab.md`](docs/eval/experiments-lab.md) |
| Diagramy | [`overview.html`](docs/architecture/overview.html), [`query-pipeline.html`](docs/architecture/query-pipeline.html) (lejek I/J), [`golden-set.html`](docs/architecture/golden-set.html), [`r0-target.html`](docs/architecture/r0-target.html) |
| Strategia testów (D-116) | [`docs/testing-strategy.md`](docs/testing-strategy.md) |

## Korpus

Dokumenty leżą w `dane/<Bank>/` (`manifest.yaml` + PDF-y) i nie trafiają do gita.
Śledzony jest `bench/corpus/manifest.yaml` (URL, sha256, liczba stron), z którego
korpus da się odtworzyć i zweryfikować (`ragger-bench extract` sprawdza sha256).

Pierwszy klient: [SimplyBot](https://github.com/fifmazurkiewicz/SimplyBot),
bankowy voicebot — używa tylko `POST /v1/search` (bez `pipeline` = dotychczasowy lejek).

Standard pracy: agent-toolkit (`AGENTS.md`). Po `git pull` uruchom
`agent-toolkit check`.

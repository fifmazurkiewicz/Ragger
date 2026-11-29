# Ragger

Samodzielny serwis RAG: przyjmuje PDF-y, a na pytanie zwraca właściwe fragmenty
z cytatami i odpowiedź opartą wyłącznie na nich albo jawne „nie wiem”. Wyszukiwanie
hybrydowe (BM25 ‖ kNN w Qdrant → RRF → Drex Max → Cohere), wszystkie modele przez
OpenRouter. Jakość mierzymy benchmarkiem na golden secie, etap po etapie.
Lokalna pokazówka — wszystko nasłuchuje na 127.0.0.1.

## Stan (2026-11-29, gałąź `feat/golden-set-v1`)

- **Szkielet:** `backend/` (FastAPI, dziś tylko `GET /health`), `frontend/`
  (React + Vite + Tailwind), `docker-compose.yml` (Qdrant v1.16.3 + backend +
  frontend), CI w `.github/workflows/ci.yml`.
- **Golden set:** `bench/` (`ragger-bench`): import korpusu, ekstrakcja Docling,
  generator kandydatów, lokalny widok przeglądu, promocja i walidator.
  Golden v1 = tylko PKO BP (119 PDF w `dane/PKOBP/`, poza gitem); dziś ROBOCZY —
  100 kandydatów (`review_status: pending`) czeka na przegląd właściciela.
- **Następny krok:** przyrost R0 — upload PDF → Docling → chunki → Qdrant →
  `/v1/search` (BM25 ‖ kNN → RRF) → fragmenty w UI + hit@k na golden v1.

## Gdzie co jest

| Temat | Dokument |
|---|---|
| Uruchomienie (backend, frontend, bench, Docker) | [`docs/development.md`](docs/development.md), [`bench/README.md`](bench/README.md) |
| Plan i przyrosty R0–R7, sprawy czekające na właściciela | [`docs/roadmap.md`](docs/roadmap.md), tablica [`docs/roadmap-kanban.html`](docs/roadmap-kanban.html) |
| Wizja i rejestr decyzji | [`docs/vision.md`](docs/vision.md), [`docs/open-questions.md`](docs/open-questions.md) |
| Pipeline, golden set, ewaluacja, Langfuse | [`docs/quality-vision.md`](docs/quality-vision.md) |
| Stack, granice serwisu, budżet latencji | [`docs/adr/0001-stack-and-service-boundaries.md`](docs/adr/0001-stack-and-service-boundaries.md) (zaakceptowana, D-112) |
| Kontrakt `/v1/search` (SimplyBot) | [`docs/api/search.openapi.yaml`](docs/api/search.openapi.yaml) (v1, zaakceptowany) |
| API indeksowania | [`docs/ingest-api.md`](docs/ingest-api.md) |
| Diagramy | [`overview.html`](docs/architecture/overview.html) (stan dziś), [`r0-target.html`](docs/architecture/r0-target.html) (docelowy R0), [`query-pipeline.html`](docs/architecture/query-pipeline.html), [`golden-set.html`](docs/architecture/golden-set.html) |
| Strategia testów (potwierdzona, D-116) | [`docs/testing-strategy.md`](docs/testing-strategy.md) |

## Korpus

Dokumenty leżą w `dane/<Bank>/` (`manifest.yaml` + PDF-y) i nie trafiają do gita.
Śledzony jest `bench/corpus/manifest.yaml` (URL, sha256, liczba stron), z którego
korpus da się odtworzyć i zweryfikować (`ragger-bench extract` sprawdza sha256).

Pierwszy klient: [SimplyBot](https://github.com/fifmazurkiewicz/SimplyBot),
bankowy voicebot — używa tylko `POST /v1/search`.

Standard pracy: agent-toolkit (`AGENTS.md`). Po `git pull` uruchom
`agent-toolkit check`.

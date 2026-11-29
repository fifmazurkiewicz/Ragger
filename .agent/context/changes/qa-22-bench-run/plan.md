# Plan — QA-22 `ragger-bench run` (część 1)

**Zaakceptowane przez koordynatora** (2026-11-29).

## Cel

CLI `ragger-bench run`: ingest korpusu PKO → mapa `doc_id` (UUID → `manifest.id`) →
golden v1 przez `POST /v1/search` (`include_stages`) → hit@1/5/10 i recall@k osobno dla
BM25, kNN, RRF (pozycje z `stages.*`), dopasowanie QA-05 → raport md+json w `bench/reports/`.

Część 1: testy na fake ingest + fake search (OpenAPI); bez prawdziwego API-11.

## Zakres

- `ingest.py`: multipart `POST /v1/documents`, poll `GET /v1/jobs/{id}` do `completed`, zapis `corpus/doc_id_map.yaml`
- `metrics.py`: sortowanie fragmentów po `stages.{bm25,knn,rrf}.rank`, hit@k, recall@k
- `runner.py`: pętla golden, httpx, raport
- `fake_api.py`: lokalny serwer zgodny z kontraktem (testy)
- `conftest`: blokada sieci poza 127.0.0.1

Poza zakresem: spaCy, prawdziwy backend, abstain jako metryka osobna (tylko pominięcie evidence).

## Decyzje

- `top_k=30` w search (RRF top 30, quality-vision)
- Case'y `must_abstain`: bez metryk retrieval; w raporcie `skipped_abstain`
- Nieznany UUID w mapie: licznik w raporcie (`unmapped_doc_ids`), dopasowanie jak QA-05
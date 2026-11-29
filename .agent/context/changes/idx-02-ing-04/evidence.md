# Weryfikacja

- Red: test_embeddings, test_bm25, test_indexing przed implementacją kończyły się
  ModuleNotFoundError odpowiednich nowych modułów.
- Green: `QDRANT_TEST_URL=http://127.0.0.1:16333 uv run pytest -q --tb=short`:
  58 PASS (w tym prawdziwy Qdrant v1.16.3 i lokalny PL model).
- `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`: PASS.
- Bez Qdrant: 45 PASS/12 skip przed dodaniem testu prawdziwego modelu PL.
- Live smoke 2026-11-29: `uv run --env-file ../.env python scripts/smoke_embeddings.py`.
  3 fragmenty korpusu PKO zapisane w golden-v1 (PDF/cache stron nieobecny w worktree),
  3 pytania, 4 płatne requests, powtórka pytania cache hit. Dense 1024 i sparse PL PASS.
  usage: 179+45+47+38=309 tokenów; usage.cost:
  0.00000179+0.00000045+0.00000047+0.00000038 = **0.00000309 USD**.
  Budżet całkowity tego zadania <0.20 USD. Brak innych płatnych wywołań.
  Klucz ładowany przez uv z autoryzowanego .env, nigdy odczytany do output/commitu.

## Regresje

| Test | Zachowanie | Chroni przed / zmiana powodująca red |
|---|---|---|
| batch_preserves_order... | batching, ordering, timeout, LRU i kopie | brak sortowania index/cache copy/eviction |
| provider_failures... (10 wariantów) | timeout/status/malformed bezpieczne i bez cache | ujawniony błąd lub zwrot wadliwego wektora |
| real_network_is_blocked... | syntetyczny klucz nie pozwala na TCP | usunięcie socket guard |
| missing_key_never_calls_transport | brak kosztu bez konfiguracji | usunięcie key check |
| flexion_shared_weights... | wspólne lematy i TF bez IDF, restart | zmiana wag lub ID przy odczycie |
| oov_and_punctuation... | OOV bez wzrostu słownika | query grow=True |
| two_instances... | wspólne trwałe ID i metadata fail closed | reset IDs / ignorowanie metadata |
| installed_polish_model... | realna fleksja PL | usunięcie lematyzacji |
| text_to_both_vectors... (2 warianty) | tekst→dense+sparse, widoczność/retry, błędy/no-op/duplicate/not-ready | brak wektora lub upsert po awarii embeddingów |

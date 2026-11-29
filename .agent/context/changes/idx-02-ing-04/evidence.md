# Weryfikacja

- Red: test_embeddings, test_bm25, test_indexing przed implementacją kończyły się
  ModuleNotFoundError odpowiednich nowych modułów.
- Green: `QDRANT_TEST_URL=http://127.0.0.1:16333 uv run pytest -q --tb=short`:
  58 PASS (w tym prawdziwy Qdrant v1.16.3 i lokalny PL model).
- `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`: PASS.
- Final po wzmocnieniu guard i przypięciu modelu: **59 PASS**, ruff/format/mypy
  PASS, `uv build` PASS (sdist + wheel).
- Celowe zepsucie sortowania embeddingów (odwrócenie wyników batch): test
  `batch_preserves_order...` RED (1 failed). Przywrócono kod; pełny GREEN 59 PASS.
- Archify: source pinned do fda612c; validate/deliver/strict check/browser-check
  PASS. Pierwszy browser-check nie mógł uruchomić Chrome w sandboxie; ponowiony
  poza sandboxem zakończył się PASS. Bez perceptual review/capture.
- Niezależny reviewer `/root/review_idx02`: approve bez findings; 19 nowych
  testów uruchomionych niezależnie PASS. Znane ograniczenia w docs/development.md.
- Niezależny re-review fda612c po wzmocnieniu guard: approve, 20 nowych testów
  PASS, dokumentacja zgodna z implementacją.
- CI https://github.com/fifmazurkiewicz/Ragger/actions/runs/46293415246
  na be31ba6: backend/frontend/bench SUCCESS, gitleaks FAILURE (3 findings).
  Bezpieczny raport --redact wskazuje commit 5ff5a537aa9dee6a3f764039f0667df321d1f8d6:
  backend/tests/secret_leak.py:21,23; bench/tests/test_secret_leaks.py:19.
  `git branch -r --contains` wskazuje wyłącznie origin/feat/r0-qa24;
  `git merge-base --is-ancestor ... HEAD` exit 1. Brak tego commitu w naszej historii.
  Skan samej gałęzi (bare single-branch clone, Gitleaks 8.24.3): 47 commits/0 findings.
  Skan wszystkich referencji po fetch: 70 commits/3 findings. Nie odczytywano ani
  nie wypisywano wykrytych wartości. Nie zmieniono reguł skanera/CI.
- `git diff --check` PASS poza generowanym HTML Archify, którego szablon ma
  trailing whitespace; HTML pozostawiono zgodny z potwierdzonym SHA/provenance.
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
| integration_marker_does_not_allow_openrouter | marker Qdrant nie zezwala na obcą sieć/DNS/UDP | poszerzenie allowlisty |
| missing_key_never_calls_transport | brak kosztu bez konfiguracji | usunięcie key check |
| flexion_shared_weights... | wspólne lematy i TF bez IDF, restart | zmiana wag lub ID przy odczycie |
| oov_and_punctuation... | OOV bez wzrostu słownika | query grow=True |
| two_instances... | wspólne trwałe ID i metadata fail closed | reset IDs / ignorowanie metadata |
| installed_polish_model... | realna fleksja PL | usunięcie lematyzacji |
| text_to_both_vectors... (2 warianty) | tekst→dense+sparse, widoczność/retry, błędy/no-op/duplicate/not-ready | brak wektora lub upsert po awarii embeddingów |

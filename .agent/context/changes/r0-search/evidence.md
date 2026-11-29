# Dowody R0 search

Krok 0: git show 8ba0bad potwierdza tylko .gitleaks.toml (7 linii); cherry-pick 3d837fe.

## Krok 1
Red: test_other_owner_cannot_replace_existing_chunk DID NOT RAISE; test_dictionary_epoch_must_match_collection brak identity. Green: 61 PASS real Qdrant, mypy PASS. Red przed poprawką równocześnie dowodzi wykrywania usunięcia zabezpieczeń.

| Test | Zachowanie | Regresja / zmiana powodująca błąd |
|---|---|---|
| other_owner_cannot_replace_existing_chunk | odmowa + oryginał widoczny tylko alice | usunięcie owner guard |
| dictionary_epoch_must_match_collection | restart działa, podmieniony/pusty słownik odrzucony, marker niewidoczny w search | usunięcie porównania epoki |

Ograniczenie R0: jeden writer backendu; lock chroni check/upsert w instancji. Wieloprocesowy zapis wymaga warunkowego zapisu lub owner-scoped storage ID przed wdrożeniem multi-user.

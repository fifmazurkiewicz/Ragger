# Progress — golden-set-v1

Kanoniczny zapis wykonania.

| Krok | Status | Notatka |
|---|---|---|
| Frame / research / decisions / plan | Done | 2026-11-29 |
| Przegląd planu | Done | drugie przejście, nie niezależne |
| Korpus (pobranie) | Done (PKO) | inny agent: 119 PDF w `dane/`; import → `bench/corpus/manifest.yaml`, sha256 OK |
| 1–7. Pakiet, modele, walidator, import, ekstrakcja, generator, przegląd, promocja | Done | 84 testy, mypy strict, ruff |
| 8. Dokumenty + tablica | Done | vision D-98, D-105–D-109; quality-vision §2; roadmap QA-03/04/20, SH-06; Q-45 |
| Implementation review | Done | niezależny agent; 10 ustaleń → Fix now, verified (`reviews/`) |
| Ekstrakcja Docling na korpusie PKO | Next | `uv sync --extra extract && uv run ragger-bench extract` (lokalnie, bez kosztów API) |
| Generowanie kandydatów | Blocked | płatne wywołania OpenRouter — czeka na zgodę właściciela; comparison wymaga 2. banku |
| Przegląd przez właściciela → golden-v1 | Planned | cel 80–100 zaakceptowanych |
| Archiwizacja zmiany | Planned | po golden-v1 |

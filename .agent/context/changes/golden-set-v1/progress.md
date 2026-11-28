# Progress — golden-set-v1

Kanoniczny zapis wykonania.

| Krok | Status | Notatka |
|---|---|---|
| Frame / research / decisions / plan | Done | 2026-11-29 |
| Przegląd planu | Done | drugie przejście, nie niezależne |
| Korpus (pobranie) | Done (PKO) | 119 PDF w `dane/PKOBP/`; ponowny import 2026-11-29 → `bench/corpus/manifest.yaml`, sha256 OK; golden v1 = tylko PKO (D-98) |
| 1–7. Pakiet, modele, walidator, import, ekstrakcja, generator, przegląd, promocja | Done | 84 testy, mypy strict, ruff |
| 8. Dokumenty + tablica | Done | vision D-98, D-105–D-109; quality-vision §2; roadmap QA-03/04/20, SH-06; Q-45 |
| Implementation review | Done | niezależny agent; 10 ustaleń → Fix now, verified (`reviews/`) |
| Ekstrakcja Docling na korpusie PKO | Done | 2026-11-29: 119/119 dokumentów, 660 stron (241 z tabelami, 11 prawie pustych → kandydaci na OCR), ~3,6 mln znaków; cache w `bench/corpus/pages/` (gitignored) |
| Generowanie kandydatów | Blocked | `--dry-run`: plan 41/36/31/20/22, ~76 wywołań, ≈ $0.42 (maks. $0.44 przy 80); płatny przebieg czeka na budżet właściciela; bez comparison w v1 |
| Przegląd przez właściciela → golden-v1 | Planned | cel 80–100 zaakceptowanych |
| Archiwizacja zmiany | Planned | po golden-v1 |

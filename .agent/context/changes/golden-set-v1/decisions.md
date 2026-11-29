# Decisions — golden-set-v1

Rejestr kanoniczny to `docs/vision.md`; tu uzasadnienia. Nowe wpisy D-105…D-109.

| ID | Decyzja | Alternatywy | Uzasadnienie |
|---|---|---|---|
| D-105 | `bench/` to samodzielny pakiet uv `ragger-bench` (Python 3.12, pydantic, PyYAML, httpx; Docling jako extra `extract`) z CLI `ragger-bench` | czekać na `backend/` (SH-05) | Golden set odblokowuje R-M4; pakiet później użyje `ragger bench` |
| D-106 | `query_class` zostaje etykietą routera (`retrieve`/`decompose`/`clarify`/`refuse`, §6); typ pytania z generatora to nowe pole `kind`: `table_lookup`, `prose`, `comparison`, `colloquial`, `multi_hop`, `abstain` | jedna etykieta `query_class: lookup` jak w przykładzie §2 | Przykład §2 mieszał dwie osie; RT-03 mierzy router na `query_class` |
| D-107 | Cytat walidowany dopasowaniem tekstowym po normalizacji (bez lematów); lematy zostają dla QA-05 | lematy spaCy także w walidatorze | Cytat ma dosłownie istnieć na stronie; lematy przepuszczałyby halucynacje |
| D-108 | Katalog `dane/` (PDF-y i manifest agenta pobierającego), `bench/corpus/pdf/` i cache tekstu stron (`bench/corpus/pages/`) są gitignored; w repo `bench/corpus/manifest.yaml` (import: url + sha256), kandydaci i golden set. Ścieżki PDF w manifeście względem `bench/corpus/`. W CI walidator działa w trybie `--schema-only` | commitować cache stron | Spójne z prośbą „PDF gitignored”; cache odtwarzalny z manifestu (sha256) |
| D-109 | Przegląd kandydatów: lokalny serwer stdlib na 127.0.0.1:8766 (wzór `scripts/roadmap_server.py`), status w `bench/golden/candidates.yaml`, zapis atomowy | Langfuse annotation queue (QA-14) | Langfuse jeszcze nie ma; repo i tak jest źródłem prawdy (D-39) |

Reguły spójności case'u (część D-106):

- `must_abstain: true` ⇔ `kind: abstain`; wtedy `expected_evidence` i
  `expected_facts` puste.
- W pozostałych: ≥1 dowód, ≥1 fakt, niepusta `reference_answer`.
- `comparison`: dowody z ≥2 różnych banków (bank z manifestu).
- `multi_hop`: ≥2 dowody.

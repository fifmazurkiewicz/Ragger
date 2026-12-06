# H0 — sync Archify + dokumentacji (po F1–F5, G1–G3)

Change-id: `h0-docs-sync`
Branch: `docs/h0-sync` (z `origin/main` @ `893f5af`)
Zakres: tylko docs i diagramy; bez `backend/`, `bench/`, golden.

## Stan wejścia (worktree przed switch)

- Branch: `feat/ui05-langfuse-trace-link` (zsynchronizowany z origin; potem scalony na main jako #223).
- Niezacommitowane: wyłącznie untracked `.agent/tmp/h-plan.patch` (zachowany, zastosowany, usunięty — nie commitowany).
- Brak innych lokalnych zmian do commitowania.

## Krok 1 — plan H

- [x] Treść H0–H4 w `docs/roadmap.md` (patch nie aplikował się czysto na świeży main — treść wstawiona; kanban przerenderowany).
- [x] Patch usunięty (nie w git).

## Krok 2 — H0

- [x] Sync diagramów Archify (`docs/architecture/*`) — revision pin `893f5af…`; overview / query-pipeline / r0-target zaktualizowane merytorycznie; idx-01/02 + golden-set: pin + fix evidence ranges.
- [x] Sync docs: `ingest-api.md`, ADR 0001, `vision.md` D-12, `voice-channel.md` (G1–G3), `quality-vision.md`, `eval/toipa-g1-findings-ragger.md`; `acl.md` już zgodne.
- [x] `archify finalize` pass (wszystkie 6 diagramów: validate/deliver/check/browser-check).
- [x] PR #225 + CI success (`47663523584`) — **ready to merge — H0** (bez merge na main)

## Rozbieżności znalezione

- Overview nadal opisywał „tylko /health” i SimplyBot wyłącznie `/v1/search` + `X-API-Key`.
- Query-pipeline: karty „F11 / plan R6”; brak F3 voice / F4 abstain / F4-REV-02.
- r0-target: tagi „plan”, „skeleton UI”.
- `ingest-api.md`: status „projekt / bez target”; przykład `X-API-Key`.
- ADR + D-12: historyczne `X-API-Key` vs Bearer (API-04).
- Archify evidence: linie poza zakresem pliku (`rerank.py`, `extract.py`, `indexing.py`); label abstain zbyt szeroki.

## Poza zakresem (świadomie)

- Statusy zadań roadmap poza H (bez nowego dowodu w kodzie).
- Golden/bench runy, backend/, reindeks PKOBP.
- QA-01 (równolegle Codex), narzędzia bench (Claude).

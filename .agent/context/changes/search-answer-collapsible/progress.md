# progress — search-answer-collapsible

## Status

**Ready to merge** · 2026-03-06 · https://github.com/fifmazurkiewicz/Ragger/pull/229 · SHA `70ae861`

## Goal

Zmniejszyć scrollowanie w Search/Answer: wyniki na górze, diagnostyka w zwijanych `<details>` + localStorage, ACL w jednej linii, clamp fragmentów.

## Done

- Implementacja frontend (PersistentDetails, Search/Answer reorder, clamp).
- Vitest 236 ✓, typecheck ✓, prettier ✓.
- Push + PR #229.
- CI: frontend/backend/backend-ingest/bench **pass**; gitleaks **fail** także na `main` (pre-existing, nie z tego PR).

## Next

Merge przez właściciela/koordynatora (bez auto-merge). Zrzut Playwright przed/po: brak w tej sesji.

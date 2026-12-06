# progress — search-answer-collapsible

## Status

Verification · 2026-03-06

## Goal

Zmniejszyć scrollowanie w Search/Answer: wyniki na górze, diagnostyka w zwijanych `<details>` + localStorage, ACL w jednej linii, clamp fragmentów.

## Done

- Branch `feat/search-answer-collapsible` z `origin/main`.
- `PersistentDetails` + `detailsStorage` (klucze `ragger.ui.details.*`).
- Search: pytanie → Wyniki → lejek / IDX-07 / UI-05; lejek i etapy domyślnie zwinięte.
- Answer (ChatAnswerFeature): źródła wyżej; operator/lejek i golden zwijane.
- ACL: jedna linia + rozwinięcie; ResultsList: nagłówek + clamp ~12 linii + „Pokaż całość” + overflow-x.
- Vitest 236 ✓, `npm run typecheck` ✓, `npm run format` ✓.

## Next

Commit → push → PR → CI → zgłosić ready to merge (bez merge).

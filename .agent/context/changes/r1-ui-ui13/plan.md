# Plan — UI-13 lejek etapów wyszukiwania (R1)

## Cel

W widoku R0/R1 (`POST /v1/search`) pokazać lejek BM25 → kNN → RRF → Drex Max → Cohere z pozycjami, score, czasem, fallbackami oraz (mock) odrzuceni na Drex; poziomy szczegółu wg `docs/ux/frontend-spec.md` §4.3 bez ról (lokalny właściciel).

## Zakres

- Komponenty `SearchFunnel`, `stageChips`, typy `Stages` + opcjonalne `drex_rejected` (mock).
- Mock Vite: pełny lejek R1 i `drex_rejected`.
- Vitest/RTL: lejek, chipy, regresja `App`.
- Roadmap UI-13 → Done; draft PR `feat/r1-ui` → `main`.

## Kryteria akceptacji

1. Tabela/lista etapów z nazwami tekstowymi (nie sam kolor).
2. Poziom 2: zwinięte „Jak to znaleziono · ms · degraded”.
3. Poziom 3: checkbox tryb diagnostyczny (localStorage).
4. Wyniki: chipy BM25/kNN/RRF/P(tak)/Cohere.
5. Testy zielone, CI zielone (cherry-pick Gitleaks).

**Zaakceptowane przez koordynatora** (2026-11-29).
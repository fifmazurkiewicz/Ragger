# Frame — search-pipeline-settings

## Problem
Właściciel chce porównać filtr trafności Drex Max vs Gemini decisions na żywych zapytaniach, bez redeployu i bez regresji SimplyBota (domyślny lejek).

## Affected
- UI Search i Answer (panel przed polem pytania)
- `POST /v1/search`, `POST /v1/answer`
- Langfuse metadata (porównanie przebiegów)
- Trace/Debug (osobny etap)

## Constraints
- Opcjonalne `pipeline`; brak = obecne domyślne zachowanie
- Allowlista modeli; niedozwolone → 422
- ACL bez zmian; tylko zalogowani
- Bez restartu `ragger-local`
- Decyzje bez rozumowania (Decisions API)

## Success
- Przełączniki etapów + decider + model w UI (localStorage)
- Gemini decisions = ten sam kontrakt noul co Drex
- Testy pytest + Vitest; smoke Drex vs Gemini ≤ 0,10 USD
- D-123 w vision; PR ready to merge (bez merge)

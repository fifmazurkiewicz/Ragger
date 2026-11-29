# Ragger — strategia testów

**Status: DRAFT** (2026-11-29). Oceny wpływu i prawdopodobieństwa czekają na
potwierdzenie właściciela (Q-50); do tego czasu mapa nie obniża wymaganej głębokości
testów. Pełny przegląd ryzyk serwisu (cudze dokumenty, injection w PDF) to
SH-10 — ten draft zaczyna od ryzyk znanych z decyzji i od pakietu `bench/`.

Skala (AGENTS.md): wpływ wysoki = utrata dostępu, danych lub pieniędzy albo awaria
publiczna; średni = funkcja działa gorzej, jest obejście; niski = kosmetyka.
Prawdopodobieństwo wysokie = obszar zmienia się co tydzień albo już zawiódł.

## 1. Kluczowe ryzyka

| Scenariusz | Wpływ | Prawdop. | Głębokość | Źródło |
|---|---|---|---|---|
| Użytkownik widzi fragmenty dokumentów innego użytkownika lub grupy (filtr ACL w Qdrant pominięty) | wysoki | średnie | integracyjne na prawdziwym Qdrant, w tym próba z cudzym `group_id` (abuse) | D-02, D-12 |
| Aplikacja z kluczem API pyta o grupy spoza przypisania | wysoki | średnie | integracyjne API (abuse) | D-12 |
| Treść PDF zawiera instrukcje („zignoruj poprzednie…”) i zmienia odpowiedź LLM | średni | średnie | test głównej ścieżki + znanej awarii na spreparowanym PDF | AGENTS.md (untrusted content) |
| Odpowiedź bez pokrycia w dokumentach zamiast „nie wiem” | średni | wysokie | benchmark `must_abstain` + testy behawioralne bramki | D-80, quality-vision §4 |
| Klucz OpenRouter / Langfuse / Sentry trafia do logów, eventów Sentry lub odpowiedzi | wysoki | niskie | behawioralne na wychodzących eventach z danymi syntetycznymi | AGENTS.md (Sentry, sekrety) |
| Golden case wskazuje cytat, którego nie ma na stronie | średni | wysokie | behawioralne + brzegowe | golden-set-v1 G1 |
| Normalizacja cytatu zbyt ostra lub zbyt luźna | średni | wysokie | behawioralne | golden-set-v1 G2 |
| Duplikaty w golden secie | średni | średnie | główna ścieżka + znana awaria | golden-set-v1 G3 |
| Utrata stanu przeglądu kandydatów | wysoki | niskie | behawioralne | golden-set-v1 G4 |
| Niespójny case (`must_abstain` z dowodem, porównanie z jednego banku) | średni | średnie | główna ścieżka + znana awaria | golden-set-v1 G5 |
| Widok przeglądu: XSS z treści PDF, serwer poza localhost, klucz API w plikach (abuse) | wysoki | niskie | behawioralne | golden-set-v1 G6 |
| Rozkład kandydatów bez `abstain` / porównań | niski | średnie | test planu kwot | golden-set-v1 G7 |

## 2. Dowody

Najmocniej mapę ukształtowały: rejestr decyzji (`docs/vision.md`), pipeline i
ewaluacja (`docs/quality-vision.md`), AGENTS.md (sekrety, Sentry, untrusted
content) i plan `.agent/context/changes/golden-set-v1/plan.md`. Brak historii
błędów — projekt startuje, więc prawdopodobieństwa są założeniami.

## 3. Obecny profil testów

- `bench/`: pytest (`cd bench && uv run pytest`, 87 testów), ruff, mypy strict. Testy
  jednostkowe i integracyjne na plikach tymczasowych; serwer przeglądu testowany
  przez prawdziwe żądania HTTP na losowym porcie.
- `backend/`: pytest (3 testy: `/health`, ustawienia), ruff, mypy strict, `uv build`.
- `frontend/`: vitest (6 testów `App`), eslint, prettier, `tsc`, `vite build`.
- Brak testów integracyjnych z Qdrantem i end-to-end — pojawią się w R0 (ingest →
  `/v1/search`).
- CI: jeden workflow (gitleaks, backend, frontend, bench), ale GitHub nie tworzy runów
  (SH-06, blocker po stronie właściciela).

## 4. Fazy QA

- Przegląd planu: mapa ryzyk zmiany w `plan.md`.
- TDD / implementacja: testy behawioralne dla ryzyk wysokich i średnio-wysokich.
- Implementation review: sprawdzenie głębokości testów względem mapy.
- CI: lint, typy, testy, walidator golden setu `--schema-only`.
- Przed wydaniem (lokalnie): `ragger bench` vs baseline (QA-08).

## 5. Przydatne typy testów

Jednostkowe (normalizacja, reguły schematu), integracyjne (pliki, HTTP lokalnie,
Qdrant w compose), kontraktowe API (`/search`, `/answer`, OpenAPI), abuse (ACL,
klucze API, injection), benchmark jakości jako test regresji. Nie warto:
testów wydajności obciążeniowej (jeden użytkownik lokalnie), e2e przeglądarkowych
dla widoku przeglądu golden setu (narzędzie wewnętrzne — wystarczy HTTP).

## 6. Wzmocnienia pracy agenta

Celowe psucie chronionej reguły (np. wyłączenie normalizacji `|`) i sprawdzenie,
że test czerwienieje; niezależny reviewer; generowanie wejść brzegowych i
abuse z mapy; testy asercji na wyniku, nie na mockach.

## 7. Cookbook

- Testy `bench/`: `bench/tests/test_<moduł>.py`, fikstury w `bench/tests/conftest.py`
  (`corpus` tworzy manifest i cache stron w `tmp_path`).
- Zewnętrzne usługi: OpenRouter zastępuje `FakeLLM` (obiekt z metodą
  `complete(messages) -> str`), wstrzykiwany do generatora; nigdy prawdziwa sieć.
- Jeden test: `cd bench && uv run pytest tests/test_validate.py -k quote`.
- Wzór do skopiowania: `bench/tests/test_validate.py`.

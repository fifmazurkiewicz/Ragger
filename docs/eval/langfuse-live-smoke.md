# Langfuse live smoke — RG-qa10-langfuse-live

Ta receptura domyka QA-10 jednym przypadkiem: synchronizuje `golden-v1`,
uruchamia nazwany eksperyment Langfuse i porównuje wynik retrievalu z baseline
QA-08. Nie uruchamia `/answer` ani pełnego golden-v1.

## Warunki

- Uruchom własny backend i Qdrant na portach innych niż współdzielone
  `8000/5175/6333`; domyślny backend receptury to `127.0.0.1:8010`.
- W lokalnym `.env` ustaw `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`,
  `OPENROUTER_API_KEY` i `RAGGER_API_KEY`. Nie wklejaj wartości do polecenia,
  raportu ani czatu.
- Backend i CLI muszą wskazywać ten sam projekt Langfuse.
- Przed uruchomieniem ustaw po stronie projektu/dostawcy twardy limit kosztu
  smoke nie większy niż 0,20 USD. Runner wykonuje tylko jeden przypadek, ale
  sam nie potrafi zatrzymać pojedynczego wywołania providera po przekroczeniu
  budżetu.
- Smoke jest ograniczony do jednego przypadku zgodnie z D-125. Pełny przebieg
  94 przypadków wykonuje wyłącznie właściciel.

## Wykonanie

Z katalogu repozytorium:

```bash
LANGFUSE_SMOKE_BACKEND_URL=http://127.0.0.1:8010 \
  ./scripts/run-langfuse-smoke.sh
```

Skrypt ładuje sekrety tylko przez `uv run --env-file ../.env`. Najpierw
synchronizuje pełny dataset ze stabilnymi UUID, potem uruchamia jeden case i
przekazuje do Langfuse osobny eksperyment powiązany z trace backendu. Na końcu
`ragger-bench compare` porównuje raport z
`bench/reports/qa08-baseline-smoke-1pct.json`; regresja daje niezerowy kod.

Powtórzenie jest bezpieczne: sync aktualizuje ten sam element datasetu. Każdy
pomiar zachowuje osobny eksperyment, aby historia nie była nadpisywana.

## Odbiór live

1. Uruchom skrypt dwukrotnie.
2. W Langfuse potwierdź jeden element datasetu dla identyfikatora wypisanego
   przez `ragger-bench sync --dry-run` oraz dwa osobne eksperymenty smoke.
3. Dla ostatniego eksperymentu potwierdź powiązanie `backend_trace_id`.
4. Zachowaj lokalnie nazwę eksperymentu i wynik `PASS`/`REGRESSION`; nie zapisuj
   sekretów ani treści `.env`.

Brak obu kluczy lub tylko jeden klucz zatrzymuje polecenie przed ingestem.

# ragger-bench — golden set

Golden v1 = tylko PKO BP (D-98): bez pytań porównawczych, dopóki nie dojdzie drugi bank.

Samodzielny pakiet (uv, Python 3.12) do budowy i walidacji golden setu Raggera
(QA-03, QA-04). Format case'u: `docs/quality-vision.md` §2; decyzje D-105–D-109.

```bash
cd bench
uv sync --locked                          # + `--extra extract` dla Doclinga (ciężki: torch)
uv run ragger-bench import ../dane/PKOBP/manifest.yaml --bank-id pko   # jeden manifest na bank: dane/<Bank>/
uv run ragger-bench extract               # Docling → corpus/pages/<doc>.json (sprawdza sha256)
uv run ragger-bench generate --dry-run    # plan kwot + szacunek kosztu, bez wywołań (dziś ≈ $0.42, maks. $0.44)
uv run --env-file ../.env ragger-bench generate --max-cost-usd 0.99   # PŁATNE; twardy limit kosztu z usage.cost OpenRoutera; zapis po każdym wywołaniu, stop przy 401/402/429
uv run ragger-bench generate --focus fees --dry-run   # pytania o kwoty/stawki: tylko taryfy (type: toip), tabele opłat; table_lookup 60% + colloquial 40%; bez --dry-run PŁATNE
uv run ragger-bench review                # http://127.0.0.1:8767 — akceptuj / popraw / odrzuć
# skróty w przeglądzie: A zatwierdź · C odrzuć · P pomiń · ← poprzedni · → następny (nieaktywne w polach tekstowych i z Ctrl/Cmd/Alt)
uv run ragger-bench promote               # zaakceptowani → golden/golden-v1.yaml (nie nadpisuje zweryfikowanego; --version golden-vN, --force)
uv run ragger-bench promote --draft 40   # roboczy set: pierwszych 40 poprawnych, oznaczony review_status: pending
uv run ragger-bench validate golden/golden-v1.yaml [--schema-only]
uv run ragger-bench run --backend http://127.0.0.1:8000   # ingest + golden → raport w reports/
uv run ragger-bench run --skip-ingest                      # z corpus/doc_id_map.yaml
uv run ragger-bench run --golden golden/golden-smoke-1pct.yaml  # smoke agenta (~1 case); pełny golden-v1 tylko ręcznie (QA-22)
```

Właściciel — smoke 1% + UI **Jakość** (bez rebuildu frontendu):

```bash
./scripts/run-smoke-1pct.sh          # z root repo; backend :8000, RAGGER_API_KEY z .env
# potem http://127.0.0.1:5173/quality → Odśwież (GET /v1/admin/quality/smoke-reports)
```

Stan 2026-11-29: korpus PKO zaimportowany i wyekstrahowany (119 dokumentów, 660 stron);
`generate` dał 150 kandydatów w 48 wywołaniach za 0,3727 USD (limit 0,99 USD).
Golden v1 zawiera 94 przypadki ze statusem reviewed/accepted. Instrukcja CI, raport zmian dokumentów i pełny run właściciela: [Faza I](../docs/bench-phase-i.md).
Przepływ: `docs/architecture/golden-set.html`.

Pliki:

| Ścieżka | W repo | Zawartość |
|---|---|---|
| `corpus/manifest.yaml` | tak | `id`, `file` (względem `corpus/`), `url`, `bank`, `type`, `version_date`, `sha256`, `pages` |
| `../dane/<Bank>/`, `corpus/pdf/` | nie | PDF-y i manifest banku (np. `dane/PKOBP/`); katalog `dane/` poza repo |
| `corpus/pages/` | nie | tekst stron z Doclinga (markdown, tabele z `|`) |
| `golden/candidates.yaml` | tak | kandydaci z generatora + status przeglądu |
| `golden/golden-v1.yaml` | tak | zaakceptowane case'y |

Klucz `OPENROUTER_API_KEY` ustaw lokalnie (np. `export` albo `.env` poza repo,
zob. `.env.example`). Generator nie zapisuje klucza ani treści błędów dostawcy.

Testy: `uv run pytest`, `uv run ruff check .`, `uv run mypy` — cookbook w
`docs/testing-strategy.md` §7.

## RT-03 — trafność klas routera (offline)

```bash
uv run ragger-bench router-eval predykcje.json
uv run ragger-bench router-eval predykcje.json --json raport.json --min-accuracy 0.8
```

`predykcje.json` to obiekt `{id_przypadku: klasa}` (retrieve / decompose / clarify /
refuse); przypadki z `golden/router-v1.yaml`. Komenda tylko porównuje etykiety:
accuracy, precision/recall/F1 per klasa, macierz pomyłek i lista błędów; brak
predykcji liczy się jako błąd, predykcja dla nieznanego przypadku jest odrzucana.
Nie wywołuje sieci ani płatnych API. Predykcje z realnego routera (Gemini Decisions `choice`,
płatne) przygotowuje właściciel. `router-v1.yaml` to zestaw **roboczy** do przeglądu;
golden-v1 się nie nadaje, bo wszystkie jego przypadki mają `query_class: retrieve`.

## QA-08 — compare smoke vs baseline (offline)

```bash
uv run ragger-bench compare baseline-smoke.json current-smoke.json
uv run ragger-bench compare baseline-smoke.json current-smoke.json --tolerance 0.01
```

Oba pliki muszą mieć `golden_version: golden-smoke-1pct`, jeden oceniony case,
ten sam `case_id` i `top_k`; pełny golden-v1 jest odrzucany. Komenda wyłącznie
czyta raporty — nie uruchamia ingest/search, benchmarku ani wywołań LLM.
Baseline wybiera właściciel z przebiegu na `main` dla tego samego korpusu i
konfiguracji; compare nie potwierdza pochodzenia commita, treści golden ani
zgodności korpusu. Jeden case to smoke, nie dowód jakości całego golden setu.

Na stdout trafia Markdown: wartości bazowe/obecne, delty per etap i ID pogorszonych
case'ów. Każdy spadek metryki agregowanej lub per-case większy od bezwzględnej
`tolerance` oznacza REGRESSION. Równość na granicy tolerancji przechodzi. Zniknięcie
istniejącej metryki/etapu to regresja bez względu na tolerancję. Nowe metryki są
pokazane jako `new`; stare raporty bez MRR/nDCG pozostają obsługiwane.
Exit: **0 PASS**, **1 REGRESSION**, **2 niepoprawne lub nieporównywalne dane**.
Nie są oceniane latencja ani odpowiedzi LLM; nie wypisujemy treści błędnych plików.

### QA-10 — dataset i eksperymenty

Powtarzalny live smoke jednego przypadku wraz z porównaniem do baseline opisuje
[`docs/eval/langfuse-live-smoke.md`](../docs/eval/langfuse-live-smoke.md). Z root
repo uruchom `./scripts/run-langfuse-smoke.sh`; domyślnie używa własnego portu
backendu `8010`, ładuje sekrety przez `uv --env-file` i kończy błędem przy
regresji QA-08.

Z katalogu bench uruchom `uv run --env-file ../.env ragger-bench sync`.
Komenda synchronizuje przypadki z golden/golden-v1.yaml do datasetu golden-v1
przez publiczne API Langfuse. Ponowienie używa tego samego UUID przypadku.
Dodatkowe rekordy datasetu pozostają dostępne. Wariant `sync --dry-run`
pokazuje identyfikator pierwszego przypadku bez zapisu.

Uruchom benchmark tym samym launcherem i z kluczami tego samego projektu
co backend. Każda udana odpowiedź search wiąże trace_id z przypadkiem,
także dla abstain. Raport lokalny zawiera nazwę eksperymentu.
Bez kluczy CLI sygnalizuje raport lokalny. Błąd publikacji kończy przebieg
z kodem błędu i częściowym raportem.

Właściciel może dodać np. `--pipeline '{"decider":"gemini_decisions","stages":{"rerank":false}}'`
do `ragger-bench run` dla backendu obsługującego ustawienia lejka. Konfiguracja trafia
do żądania search. Nazwa eksperymentu obejmuje ustawienia decidera, etapy, stan AG-02
i AG-03, top_k i identyfikator przebiegu. Domyślne AG-02 i AG-03 są wyłączone.
Niestandardowe przełączniki wymagają obsługi przez docelowy backend.
Dla porównań stosuj przypadki zsynchronizowane z golden-v1.

`run --dry-run` wyświetla docelowy dataset, identyfikator pierwszego
przypadku i konfigurację bez ingestu ani wywołań modelu.
W main z 7b9b6cc search działa z domyślną konfiguracją. Obsługę wyboru
etapów i decidera wprowadza PR #234. Przełączniki AG-02 i AG-03 wymagają
kolejnej wersji API. Błąd 422 dla nadpisania zatrzymuje przebieg.
Publikacja eksperymentu używa OTLP/HTTP w wersji ingestu 4 i numeru
datasetu odczytanego przed ingestem korpusu.

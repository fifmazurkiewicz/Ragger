# Laboratorium eksperymentów — rozmiar fragmentów i liczba dokumentów (RG-experiments-lab-design)

Status: specyfikacja (2026-12-19), prośba właściciela. Adresaci: **runner** (codex, rozszerzenie `ragger-bench`)
i **UI** (cursor, frontend). Ten dokument niczego nie implementuje.

## 1. Pytania, na które odpowiadamy

| ID | Pytanie | Parametr |
|---|---|---|
| H1 | Jak maksymalny rozmiar fragmentu (chunka) wpływa na jakość trafień, jakość odpowiedzi i czas? | `chunk_max_chars` |
| H2 | Jak liczba zwracanych/podawanych do odpowiedzi dokumentów wpływa na jakość i czas? | `top_k` |
| H3 | Czy te dwa parametry oddziałują (np. małe chunki wymagają większego `top_k`)? | siatka `chunk × top_k` |

Wynik ma wskazać konfigurację na froncie Pareto (jakość vs czas vs koszt) i uzasadnić ewentualną zmianę
domyślnych (dziś `MAX_TEXT_CHARS=1500`, `top_k=5`).

## 2. Stan wyjściowy (z kodu na `main`)

- Chunkowanie: `backend/src/ragger/ingest/chunking.py` — `MAX_TEXT_CHARS = 1500` i `MAX_TABLE_CHARS = 8000` to **stałe**;
  eksperyment wymaga ich parametryzacji (wymaganie B-1 poniżej). Tabel nie ruszamy (wynik tabel byłby zaburzony).
- Wyszukiwanie: `top_k` w `/v1/search` i `/v1/answer` to 1…30, domyślnie 5; wewnętrznie BM25 i kNN dają po
  `RETRIEVAL_TOP_K=30` (D-129), decider i rerank dostają top 30, do odpowiedzi trafia `top_k` fragmentów.
- Bench: `ragger-bench run --top-k N --pipeline '<json>'` mierzy hit@k/recall per etap na golden-v1 (QA-22);
  trafienie liczy się po **cytacie na stronie** (dopasowanie znormalizowane), więc golden **przeżywa zmianę
  chunkowania** (`docs/quality-vision.md` §2).
- Pomiar czasu: `timings_ms` w odpowiedzi (`bm25_knn`, `gemini_decisions`, `rerank`, `total`); SSE ma czasy etapów.

## 3. Parametry

| Parametr | Wartości | Uwagi |
|---|---|---|
| `chunk_max_chars` | 600, 1000, **1500** (baza), 2200 | Tylko chunki tekstowe; wymaga reindeksu do osobnej kolekcji. |
| `top_k` | 1, 3, **5** (baza), 8, 12, 20 | Zmienia się w żądaniu, bez reindeksu. |
| Stałe | `pipeline` domyślny (decider Gemini Decisions od D-132, Cohere), model odpowiedzi domyślny, korpus i golden bez zmian | Zmiana czegokolwiek innego unieważnia porównanie. |

**Strategia siatki (kontrola kosztu):** faza 1 = *one-at-a-time* wokół bazy: 4 + 6 − 1 = **9 konfiguracji**
(wszystkie wartości `chunk` przy `top_k=5` oraz wszystkie `top_k` przy `chunk=1500`). Faza 2 (opcjonalna, po
akceptacji kosztu) = pełna siatka 4 × 6 = 24 tylko dla 2–3 najlepszych obszarów z fazy 1. Wartości są
parametrami runnera (`--chunks`, `--top-ks`), lista powyżej to domyślne.

`top_k` przy `phase=retrieval` nie wymaga osobnego przebiegu zapytań na chunk: dla tej samej kolekcji można pobrać
`top_k=20` raz i obliczyć metryki @k dla mniejszych `k` z tej samej listy — **o ile** lejek jest deterministyczny
na poziomie rankingu (decider/rerank dostają zawsze top 30). Runner zapisuje `top_k_mode: "prefix_of_20"` lub
`"separate_calls"`; czasów z trybu `prefix_of_20` **nie** używa się do porównań szybkości (czasy tylko z wywołań
o rzeczywistym `top_k`).

## 4. Zbiór pytań

Źródło: `bench/golden/golden-v1.yaml` (94 pytania, `reviewed/accepted`): `table_lookup` 24, `colloquial` 24,
`abstain` 20, `prose` 18, `multi_hop` 8.

| Podzbiór | Skład | Użycie |
|---|---|---|
| `all` | 94 | faza `retrieval` (bez LLM odpowiedzi) |
| `lab-core` | 30, warstwowo po `kind` (stały seed, lista id zapisana w wyniku jako `subset_ids_hash`) | faza `answer` (płatna) |
| `abstain` | 20 | osobny wskaźnik „fałszywej odpowiedzi”; **nie** wchodzi do hit/recall |

Przypadki `abstain` nie mają dowodów: nie liczą się do hit@k, mają własne metryki (§5).

## 5. Metryki

**Jakość wyszukiwania (deterministyczne, bez LLM):** `hit_at_k` (czy dowód jest w pierwszych `k`=`top_k` wynikach),
`recall_at_k` (przypadki wieloźródłowe), `mrr`, `ndcg_at_10` (liczone z listy zwróconej; przy `top_k<10` przycięte
do `top_k`), `first_evidence_rank`. Liczone tylko na przypadkach z dowodem (n=74); `k` = faktyczny `top_k` konfiguracji.

**Kontekst:** `context_chars` — suma znaków `text` zwróconych fragmentów (miara kosztu i obciążenia modelu);
`context_chars_mean` w podsumowaniu. Pozwala odróżnić efekt „więcej tekstu” od „lepszy tekst”.

**Jakość odpowiedzi (faza `answer`, na `lab-core`):**
- `answer_fact_hit` — wszystkie `expected_facts` występują w odpowiedzi (normalizacja jak w golden, D-107);
- `citation_hit` — któreś z `sources` odpowiedzi pokrywa dowód (dokument + strona);
- `abstain_correct` — przy `must_abstain` odpowiedź to „Nie wiem”; `false_answer_rate` = 1 − to;
- `grounding_removed` — liczba zdań usuniętych przez weryfikację (gdy włączona), jako sygnał jakości.
LLM-judge (RAGAS/DeepEval) **poza zakresem** tej wersji; uruchamia go wyłącznie właściciel, ręcznie.

**Szybkość:** `latency_ms.p50/p95` dla `total` i per etap z `timings_ms`; w fazie `answer` dodatkowo
`ttft_ms` (do pierwszego tokenu SSE) i `answer_total_ms`. Reguły pomiaru: 1 rozgrzewka odrzucona, 3 powtórzenia
na przypadek (mediana), zapytania **sekwencyjnie** (bez współbieżności), losowa kolejność konfiguracji, ten sam
backend i ta sama pora; przebiegi z `degraded` lub `error_code` są liczone osobno (`n_degraded`, `n_errors`) i
**wykluczone** z agregatów czasu i jakości (inaczej mylą porównanie).

**Koszt:** `cost_usd` per konfiguracja z `usage.cost` dostawcy (jak `bench/golden/spend.yaml`), nigdy z szacunku.

**Wiarygodność porównań:** porównania sparowane na tych samych przypadkach względem `baseline_config_id`:
`delta`, 95% przedział (bootstrap, 2000 prób, stały seed), `n_pairs`; `reliable=false`, gdy przedział obejmuje 0 lub
`n_pairs < 30`. UI nie pokazuje „lepsze/gorsze” bez `reliable=true`. Przy n≈70 różnice poniżej ~8 pp są zwykle szumem —
runner dopisuje to ostrzeżenie do `warnings`.

## 6. Budżet kosztu i zatwierdzanie

- Domyślny limit przebiegu: `--max-cost-usd 0.50`; limit dobowy laboratorium: 2,00 USD; księga wydatków
  `bench/golden/lab-spend.yaml` (jak `spend.yaml`, aktualizowana po **każdym** płatnym wywołaniu); przerwanie
  *przed* wywołaniem, które mogłoby przekroczyć limit (`budget.aborted=true`, wynik częściowy zapisany).
- **Skąd koszt (zmiana po implementacji):** backend nie zwraca kosztu wywołań, a licznik zużycia konta dostawcy
  (`/api/v1/key`) jest opóźniony i wlicza ruch innych sesji — dlatego **budżet egzekwuje konserwatywne
  oszacowanie** (`wywołania × unit_cost_usd`, domyślnie 0,003 USD za wyszukiwanie; wywołanie `answer` waży 4×).
  Wynik ma `budget.cost_basis`, `unit_cost_usd` i informacyjne `measured_account_delta_usd`; `--strict-meter`
  każe egzekwować licznik konta (zawyża). Koszt nie jest więc „zmierzony per konfiguracja”, tylko policzony.
- `--dry-run` drukuje plan: liczbę konfiguracji, wywołań i oszacowanie; `--trial` robi próbę (baza, 2 przypadki,
  limit 0,05 USD).
- **Faza `retrieval`** wywołuje embedding, Gemini Decisions i Cohere (płatne, ale małe), **faza `answer`** dodatkowo LLM
  odpowiedzi — dlatego tylko `lab-core` × 2–3 konfiguracje.
- Start przebiegu wymaga jawnej zgody człowieka na pokazany koszt (UI: przycisk potwierdzenia z kwotą; CLI:
  `--approve-cost-usd X`, bez tego tylko `--dry-run`). Agenci uruchamiają najwyżej smoke (1–2 przypadki, limit
  łączny 0,20 USD, D-125); pełne przebiegi robi właściciel.
- Wyniki i raport nigdy nie zawierają kluczy, treści fragmentów ani pełnych odpowiedzi — tylko identyfikatory i liczby
  (treść UI dociąga przez `GET /v1/chunks/{id}` w ramach uprawnień).

## 7. Format wyników (`experiment-run.v1`)

Jeden plik JSON na przebieg: `bench/reports/lab/<run_id>.json`. Przykład z polami i placeholderami:
[`experiments-lab-example.json`](experiments-lab-example.json) (fixture dla UI).

```
{ schema, run_id, created_at, git_sha,
  phase: "retrieval" | "answer",
  golden: { file, version, n_total, subset, subset_ids_hash },
  baseline_config_id,
  budget: { max_cost_usd, spent_usd, aborted, abort_reason },
  configs: [ { config_id,                      // np. "c1000-k8"
               params: { chunk_max_chars, top_k, pipeline },
               collection,                      // kolekcja eksperymentalna
               ingest: { chunks_total, chars_p50, chars_p95, seconds },
               summary: { n_cases, n_scored, n_abstain, n_errors, n_degraded,
                          quality: { hit_at_k, recall_at_k, mrr, ndcg_at_10, abstain_correct,
                                     answer_fact_hit?, citation_hit?, false_answer_rate? },
                          context_chars_mean,
                          latency_ms: { p50, p95, by_stage: {…: {p50,p95}}, ttft_p50? },
                          cost_usd },
               by_kind: { <kind>: { n, hit_at_k, latency_p50_ms } },
               cases: [ { case_id, kind, hit, first_evidence_rank, recall, context_chars,
                          latency_ms, degraded[], error_code, returned_chunk_ids[],
                          answer?: { fact_hit, citation_hit, abstained, ttft_ms } } ] } ],
  comparisons: [ { config_id, vs, metric, delta, ci95:[lo,hi], n_pairs, reliable } ],
  warnings: [ string ] }
```

Reguły: `error_code` pochodzi z katalogu `docs/api/errors.md`; `degraded` z zamkniętej listy kontraktu `/v1`; plik jest
tylko do dopisywania w trakcie przebiegu (zapis atomowy po każdej konfiguracji), więc przerwanie nie gubi wyników;
zmiana schematu = nowa wartość `schema` (`experiment-run.v2`), UI odrzuca nieznaną wersję z czytelnym komunikatem.

## 8. Wymagania dla runnera (codex)

| ID | Wymaganie |
|---|---|
> **Stan implementacji (RG-experiments-runner):** B-1…B-5 wdrożone (`CHUNK_MAX_TEXT_CHARS`, `QDRANT_COLLECTION`,
> `ragger-bench lab`, `lab.py`/`lab_stack.py`/`lab_cli.py`, testy `bench/tests/test_lab.py`). Backend lab startuje
> **na własnym porcie** (domyślnie od 28000) z **własnym Qdrant** (`--qdrant-url`; porty 6333/8000/5175 oraz stacku
> cursora 16333/18000/15173 są odrzucane), z własnym katalogiem danych i bez kluczy (tryb lokalny R0); po przebiegu
> kolekcje i dane są usuwane (`--keep` je zostawia). Wspólny `corpus/doc_id_map.yaml` nie jest zapisywany.
> Historyczne (przed D-132; od 2026-12-21 domyślny decider to Gemini Decisions). Domyślny decider Drex Max zwracał 2026-12-19 HTTP 404 od dostawcy (`decision_skip_reason=http_404`), więc cały
> lejek był `degraded` i wypadał z agregatów — przebiegi używają jawnie `--pipeline '{"decider":"gemini_decisions"}'`
> (zapisane w `params.pipeline`).
>
> Użycie: `uv run --env-file <env> ragger-bench lab --subset lab-core --max-cases 12 --pipeline '{"decider":"gemini_decisions"}' --approve-cost-usd 0.45 --qdrant-url http://127.0.0.1:26333 --env-file <env>`
> (`--max-cases` równomiernie zawęża podzbiór; `--dry-run` / `--trial` bez zgody kosztowej).

| B-1 | Parametr maksymalnego rozmiaru chunka tekstowego (ustawienie `CHUNK_MAX_TEXT_CHARS`, domyślnie 1500, w `.env.example` i docs) zamiast stałej; ta sama wartość wpływa na `chunk_id` tylko przez treść, więc reindeks do osobnej kolekcji nie koliduje z produkcyjną. |
| B-2 | Osobna kolekcja eksperymentalna na konfigurację chunka (`ragger_exp_<run>_<chunk>`); **nie** dotykać aliasu produkcyjnego (OPS-02) ani współdzielonego Raggera (8000/6333); sprzątanie kolekcji po przebiegu lub flaga `--keep`. |
| B-3 | `ragger-bench lab` (`--chunks`, `--top-ks`, `--phase`, `--subset`, `--max-cost-usd`, `--approve-cost-usd`, `--dry-run`, `--out`) generuje plik `experiment-run.v1`. |
| B-4 | Mapowanie trafień po cytacie (istniejące `match.py`), bez zależności od `chunk_id`. |
| B-5 | Testy offline na `fake_api.py`: schemat wyniku, przerwanie budżetem, wykluczanie `degraded`, sparowane przedziały. |

**B-6 (dodane po pierwszym przebiegu):** rerank Cohere miał na sztywno `top_n = min(5, …)`; ustawienie `RERANK_TOP_N`
(domyślnie 5 = zachowanie opublikowane, 1…30) pozwala badać `top_k` > 5. Runner ustawia je automatycznie na
największy `top_k` planu i zapisuje w wyniku jako `backend.rerank_top_n`.

## 8a. Pierwszy przebieg (2026-12-19) i co z niego wynika

Dane: `bench/reports/lab/20261219T223047Z.json` (9 konfiguracji OAT: chunk 600/1000/1500/2200 przy `top_k=5` oraz
`top_k` 1/3/5/8/12/20 przy chunku 1500) i `…T224955Z.json` (`top_k` 5/12/20 z `RERANK_TOP_N=20`). Podzbiór:
`lab-core` zawężony do **12 pytań** (`--max-cases 12`; 9 ocenianych, 3 abstain), decider `gemini_decisions`,
oszacowany koszt 0,351 + 0,117 USD (licznik konta pokazał mniej: 0,21 + 0,04 USD, informacyjnie).

| Konfiguracja | chunków w indeksie | hit@k | recall@k | MRR | kontekst (zn.) | p50 ms |
|---|---|---|---|---|---|---|
| chunk 600, k=5 | 2281 | 0,89 | 0,83 | 0,83 | 1956 | 1099 |
| chunk 1000, k=5 | 1473 | 1,00 | 0,94 | 0,87 | 2496 | 1116 |
| **chunk 1500, k=5 (baza)** | 1081 | 1,00 | 0,94 | 0,89 | 2924 | 613 |
| chunk 2200, k=5 | 872 | 1,00 | 0,94 | 0,81 | 3617 | 1197 |
| chunk 1500, k=1 | 1081 | 0,89 | 0,83 | 0,83 | 1233 | 1031 |
| chunk 1500, k=3 | 1081 | 1,00 | 0,94 | 0,89 | 2556 | 622 |
| chunk 1500, k=8 / 12 / 20 | 1081 | 1,00 | 0,94 | 0,89 | 2924 | 648–731 |

**Czego to NIE dowodzi:** n = 9 ocenianych przypadków, wszystkie porównania `reliable=false`; różnice w jakości to 1
przypadek. Czasy są zaszumione (konfiguracje idą po kolei rosnącym chunkiem, backend i dostawca są współdzielone z
innym ruchem; 1 powtórzenie). Wnioski o jakości wymagają pełnych 74 przypadków, a o czasach ≥ 3 powtórzeń.

**Co jest już pewne (mechanika, nie statystyka):**
1. **`top_k` > 5 nic nie zmienia przy deciderze.** Etap decyzji (próg P(tak) ≥ 0,75) przepuszcza 0–5 fragmentów
   (w próbie: 3× 0, 3× 1, 4× 2, 1× 4, 1× 5), więc `top_k` rzadko jest ograniczeniem, a wynik jest ≤ 5 niezależnie od
   `RERANK_TOP_N`. Pytanie H2 dla większych `top_k` wymaga przebiegu z `{"decider":"none"}` (wtedy `top_k` ogranicza
   wynik) — **do zatwierdzenia kosztu** (≈ 0,12 USD oszac. na 3 konfiguracje × 12 pytań).
2. **Rozmiar chunka zmienia indeks 2,6×** (872 → 2281 chunków przy 2200 → 600 zn.) i kontekst (1,9k → 3,6k zn.);
   chunk 600 stracił jedno trafienie (hit 0,89), chunk 2200 miał najgorszy MRR (0,81) — oba to różnice jednego przypadku.
3. **Domyślny decider Drex Max zwracał HTTP 404 od dostawcy** (`decision_skip_reason=http_404`): cały lejek był
   `degraded`. To problem środowiska/dostawcy poza tą kartą — wart zgłoszenia właścicielowi.

## 9. Wymagania dla UI (cursor)

Strona „Laboratorium” (zgodnie z bazą UI: VARIANCE 3, MOTION 2, DENSITY 6; istniejące komponenty i tokeny):
1. **Faza 1 (bez backendu):** wczytanie pliku `experiment-run.v1` (wybór pliku), walidacja `schema`, czytelny błąd dla
   nieznanej wersji.
2. **Podgląd planu:** formularz siatki (`chunks`, `top_k`), liczba konfiguracji, szacunek kosztu i czasu z `--dry-run`;
   przycisk startu zawsze z potwierdzeniem kwoty (zatwierdzenie człowieka); stan „przekroczony limit”.
3. **Wyniki:** tabela konfiguracji (sortowalna: jakość, p50, p95, koszt, kontekst), **wykres jakość vs p95**
   z frontem Pareto, **mapa ciepła** `chunk × top_k` (wybór metryki), rozbicie per `kind`, `reliable=false` oznaczone
   i nieinterpretowane jako zwycięstwo.
4. **Drill-down przypadku:** pytanie, pozycja dowodu w każdej konfiguracji, `degraded`/`error_code`; treść
   fragmentu dociągana przez `GET /v1/chunks/{id}`.
5. Dostępność: semantyczne tabele, nawigacja klawiaturą, widoczny fokus, wykresy z odpowiednikiem tabelarycznym,
   stany ładowania/błędu/pusty, układ responsywny, cele dotyku 44 px, `prefers-reduced-motion`.

## 10. Kryteria ukończenia i ryzyka

- Przebieg `retrieval` na pełnym golden i bazowej konfiguracji odtwarza hit@5 z istniejącego `ragger-bench run`
  (tolerancja 0 — to sprawdza poprawność runnera).
- Dwa przebiegi tej samej konfiguracji różnią się w jakości o 0 (ranking deterministyczny) i w p50 o mniej niż 15%
  (inaczej szum pomiaru jest za duży i `reliable` zostaje `false`).
- Ryzyka: (1) mały zbiór (n≈74 z dowodem) — wnioski ostrożne, stąd przedziały; (2) dostawca (429/limity) zniekształca
  czasy — wykluczanie `degraded`; (3) zmiana chunkowania zmienia liczbę chunków i koszt embeddingu — `ingest`
  w wyniku; (4) ranking filtra decyzji i Cohere zależy od modelu dostawcy — zapis `git_sha` i modeli w `params.pipeline`.
- Do decyzji właściciela: czy wartości z §3 są właściwe; czy faza `answer` ma ruszyć po fazie 1; limity z §6.

Diagram przepływu danych (Archify) zostanie dodany razem z implementacją runnera (B-3); ta specyfikacja go nie zawiera.

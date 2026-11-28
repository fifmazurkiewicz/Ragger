# Ragger — jakość, eksperymenty i routing (analiza i wizja)

Status: propozycja do dyskusji (2026-11-28). Decyzje trafiają do
`docs/vision.md`, otwarte kwestie do `docs/open-questions.md` (Q-13–Q-20).

## 1. Problem, który rozwiązujemy

Ragger ma kilka ruchomych części: chunking, BM25, kNN, fuzję, filtr przed
rerankerem, reranker, prompt odpowiedzi i router zapytań. Każda zmiana (nowy
prompt, inny model, inny chunking) może poprawić jeden typ pytań i zepsuć inny.
Bez pomiaru zostaje tylko „wydaje się lepiej”. Potrzebujemy trzech rzeczy:

1. **Widzieć**, co się dzieje w każdym zapytaniu (który etap zgubił dobry
   dokument).
2. **Zmieniać prompty bez deployu** i wiedzieć, która wersja jest na produkcji.
3. **Jedną komendą** puścić 50–100 golden case'ów i dostać werdykt
   „poprawa / bez zmian / regresja” z listą przypadków, które się zmieniły.

## 2. Role narzędzi (kto za co odpowiada)

| Narzędzie | Rola w Raggerze | Czego **nie** robi |
|---|---|---|
| **Langfuse** (self-hosted) | System zapisu: trace'y każdego zapytania (span na etap), zarządzanie promptami (wersje + etykiety `staging`/`production`), datasety (golden set), eksperymenty (przebiegi datasetu), score'y, kolejka adnotacji do weryfikacji golden case'ów, playground promptów | Nie uruchamia testów w CI |
| **Promptfoo** | Runner testów promptów: macierz prompt × model × przypadki, asercje (fakty, rubryka LLM, faithfulness, własne asercje Python), CI, przeglądarka wyników `promptfoo view` | Nie przechowuje golden setu ani trace'ów |
| **`ragger bench`** (własne CLI) | Benchmark całego pipeline'u etap po etapie na golden secie; porównanie z baseline'em i werdykt regresji; wyniki wysyła do Langfuse jako eksperyment | Nie zastępuje Langfuse UI |
| **Playground Raggera** (React) | Szybkie ręczne sprawdzenie: pytanie → wynik każdego etapu → link do trace'u w Langfuse; dodanie przypadku do golden setu; widok raportu ostatniego benchmarku | Nie jest edytorem promptów (to Langfuse) |

Zasada: **nie budujemy własnego UI do ewaluacji.** Edycja promptów i przegląd
trace'ów dzieją się w Langfuse, porównania macierzowe w `promptfoo view`, a nasz
frontend tylko spina to linkami i pokazuje werdykt.

## 3. Jak to działa razem

```
                 ┌──────────── Langfuse ────────────┐
                 │ prompts (staging / production)   │
                 │ datasets: golden-v1 (50–100)     │◄── sync z repo (bench/golden/*.yaml)
                 │ traces / scores / experiments    │
                 └───▲──────────▲───────────▲───────┘
      pobiera prompt │          │ trace     │ wyniki eksperymentu
       (cache + fallback)       │           │
 ┌───────────────────┴──────────┴───┐   ┌───┴──────────────────────────┐
 │ Ragger API                        │   │ ragger bench (CLI)           │
 │ router → BM25 ‖ kNN → RRF         │◄──│ golden set → /search,/answer │
 │ → pre-filter → rerank → answer    │   │ metryki per etap → werdykt   │
 └───────────────────▲──────────────┘   └──────────────────────────────┘
                     │ provider HTTP
              ┌──────┴───────┐
              │ promptfoo     │  prompty z langfuse://answer@staging
              │ eval + view   │  asercje na odpowiedzi i cytatach
              └──────────────┘
```

### Cykl zmiany promptu

1. Edytujesz prompt `answer` w Langfuse i zapisujesz go jako nową wersję z
   etykietą `staging`.
2. `promptfoo eval` porównuje `production` i `staging` na golden secie (provider
   = Ragger HTTP, więc testujemy prawdziwy RAG, a nie sam prompt).
3. `ragger bench --prompt-label staging` daje werdykt na całym pipeline.
4. Werdykt „poprawa” albo „bez zmian” → przenosisz etykietę `production`.
   Regresja → poprawiasz prompt albo akceptujesz ją świadomie z uzasadnieniem.
5. Ragger pobiera prompty z Langfuse z cache'em i lokalnym fallbackiem z repo,
   więc awaria Langfuse nie zatrzymuje odpowiedzi.

## 4. Golden set i benchmark regresji

### Golden case

```yaml
id: fees-atm-abroad-001
query: "Ile kosztuje wypłata z bankomatu za granicą kartą debetową?"
query_class: factual_lookup          # etykieta dla routera (sekcja 5)
filters: {}                          # opcjonalne filtry dokumentów
expected_evidence:                   # NIE chunk_id — przeżywa zmianę chunkingu
  - doc: "toip-bank-a-2026.pdf"
    page: 4
    quote: "Wypłata gotówki z bankomatu za granicą"
expected_facts:                      # co odpowiedź MUSI zawierać
  - "3% wartości transakcji"
  - "min. 10 zł"
must_abstain: false                  # true = poprawna odpowiedź to „nie wiem”
tags: [fees, table, bank-a]
```

Dowód (evidence) dopasowujemy po dokumencie, stronie i cytacie, a nie po ID
chunka. Dzięki temu golden set przeżywa zmianę chunkingu, a o porównanie
chunkingów nam właśnie chodzi.

Skład 50–100 przypadków, żeby wynik coś mówił: ~50% lookup z tabel, ~20%
procedur „jak…”, ~10% porównań, ~10% pytań bez odpowiedzi w dokumentach (test
„nie wiem”) i ~10% parafraz i błędów jak z mowy (dla SimplyBot).

### Metryki per etap (żeby wiedzieć, *gdzie* jest problem)

| Etap | Metryka | Pytanie, na które odpowiada |
|---|---|---|
| Router | trafność klasy | Czy zapytanie poszło właściwą ścieżką? |
| Retrieval (BM25, kNN, RRF osobno) | recall@30, MRR | Czy dobry fragment w ogóle trafił do kandydatów? |
| Pre-filter / reranker | recall@5, nDCG@5, zysk vs przed rerankiem | Czy rerank wypycha dobry fragment na górę? |
| Odpowiedź | pokrycie `expected_facts` (LLM-judge), faithfulness, poprawność cytatów, trafność „nie wiem” | Czy odpowiedź jest poprawna i oparta na dowodach? |
| Całość | latencja p50/p95 per etap, koszt / zapytanie | Czy nie płacimy za poprawę zbyt drogo? |

### Werdykt regresji

- **Baseline** to ostatni zaakceptowany przebieg na `main` (`bench/baselines/main.json`
  + eksperyment w Langfuse).
- **Per przypadek** każda metryka dostaje status: `poprawa` / `bez zmian` /
  `regresja`. Raport wymienia z nazwy przypadki, które się zmieniły (to więcej
  niż sama średnia).
- **Werdykt:** `REGRESJA`, jeśli metryka spadła poniżej tolerancji (np.
  recall@5 −2 pp, pokrycie faktów −3 pp) albo jeśli co najmniej 3 przypadki
  przeszły z „dobrze” na „źle”. `POPRAWA`, jeśli jest wzrost ponad tolerancję i
  brak regresji. W pozostałych przypadkach `BEZ ZMIAN`.
- **Szum LLM-judge:** temperatura 0, przypięte modele sędziów, a przypadki
  graniczne liczone 2 razy. Metryki retrieval są deterministyczne i to one są
  twardą bramką.
- **CI:** podzbiór ~20 przypadków przy każdym PR, pełny set ręcznie lub nocą.

## 5. Mały, szybki model („Basal”): router zapytań i filtr przed rerankerem

> Nie znalazłem narzędzia o nazwie „Basal”. Interpretuję to jako mały, szybki
> model (klasyfikator) używany do routingu i wstępnej oceny trafności.
> Do potwierdzenia w Q-16.

### 5.1 Router zapytań w Raggerze

Klasyfikuje zapytanie przed wyszukiwaniem i wybiera ścieżkę:

| Klasa | Przykład | Ścieżka |
|---|---|---|
| `factual_lookup` | „ile kosztuje przelew natychmiastowy” | szybki hybrid search, preferencja chunków-tabel, top 5 |
| `procedural` | „jak zastrzec kartę w aplikacji” | hybrid + rerank, większe chunki sekcji |
| `comparison` | „który bank ma tańsze konto” | rozbicie na podzapytania per dokument/bank, łączenie |
| `needs_clarification` | „a ile to kosztuje?” bez kontekstu | zwrot prośby o doprecyzowanie, bez wyszukiwania |
| `out_of_scope` | „jaka będzie pogoda” | odmowa bez wyszukiwania i bez LLM |

Implementacja jako kaskada (najtańsze najpierw):
**reguły → klasyfikator embeddingowy na przykładach → mały LLM przy niskiej
pewności.** Docelowo fine-tune małego modelu bazowego, gdy zbierzemy etykiety
z trace'ów Langfuse. Router dodaje kilka–kilkanaście ms przy embeddingach i
~200–400 ms przy LLM, więc dla voicebota liczy się kaskada.

### 5.2 Filtr przed rerankerem / zamiast rerankera

Reranker przez OpenRouter (D-25) jest najdroższym i najwolniejszym etapem.
Mały model ocenia trafność 30 kandydatów, odcina oczywiste śmieci i do drogiego
rerankera trafia ~10, albo w ogóle zastępuje reranker. Benchmark porównuje
4 warianty: brak / sam filtr / sam reranker / filtr + reranker, na
`recall@5`, `nDCG@5`, latencji i koszcie. Decyzja wynika z liczb.

### 5.3 Router w SimplyBot

SimplyBot ma własny router (intencje bankowe → flow, Ragger albo eskalacja;
SimplyBot Q-03). **Nie routujemy dwa razy:** SimplyBot przekazuje do Raggera
podpowiedź `query_class` (np. `fees_question` → `factual_lookup`), a Ragger
wtedy pomija własną klasyfikację. Wspólne jest podejście (kaskada, dataset
etykiet w Langfuse, metryka trafności w benchmarku), a nie zbiór klas.

## 6. Prompty pod zarządzaniem Langfuse

| Prompt | Używany w | Testowany przez |
|---|---|---|
| `answer` | `/answer` | promptfoo + bench (pokrycie faktów, faithfulness, cytaty) |
| `router` | router (fallback LLM) | bench (trafność klasy) |
| `rerank` | reranker LLM | bench (nDCG@5) |
| `query_rewrite` | warstwa agentowa (P1) | bench (recall) |
| `judge_facts`, `judge_faithfulness` | benchmark | ręczna kalibracja na 20 przypadkach |

## 7. Ryzyka i koszty

- **Langfuse self-hosted jest ciężki.** v3 to ok. 6 kontenerów (web, worker,
  Postgres, ClickHouse, Redis, S3/MinIO), które zajmą kilka GB RAM na laptopie.
  Alternatywą jest Langfuse Cloud (darmowy plan), ale dane wychodzą na zewnątrz.
  Decyzja w Q-14.
- **Koszt benchmarku:** 100 przypadków × (reranker LLM + odpowiedź + 2 sędziów)
  daje kilkaset wywołań LLM na przebieg. Dlatego w CI chodzi podzbiór, a pełny
  set ręcznie lub nocą.
- **Promptfoo nie czyta datasetów Langfuse** (nie znalazłem potwierdzenia).
  Golden set trzymamy w repo jako YAML i synchronizujemy skryptem do Langfuse i
  do promptfoo. Q-13.
- **Dryf golden setu:** przy zmianie dokumentów przypadki z nieaktualnym
  `expected_evidence` są oznaczane do przeglądu w kolejce adnotacji Langfuse,
  nie usuwane po cichu.

# Ragger — pipeline, ewaluacja etap po etapie i Langfuse

Status: sync 2026-12-09 po fazach I/J (rejestr: `docs/vision.md`). Diagram:
`docs/architecture/query-pipeline.html`. Golden v1 = tylko PKO BP (D-98), 94 case'y.

## 1. Pipeline zapytania (stan na `main`)

```
zapytanie + grupy (+ opcjonalne pipeline D-123)
  │
  ├─ router w /v1/answer (bramka) ──► retrieve / clarify / refuse / decompose (sekcja 6)
  ├─ AG-01: normalizacja deterministyczna zawsze (µs)
  │         Haiku 5.5 bez reasoning tylko: voice LUB 0 trafień po deciderze (D-124)
  │
  ├─ BM25 (sparse, lematy spaCy)      top 30 ┐  flagi stages.bm25/knn; D-129
  ├─ kNN (dense, baai/bge-m3)         top 30 ┤  ACL w Qdrant
  │                                          ▼
  ├─ RRF w kodzie Raggera  ──────────────► top 30
  ├─ Decider `noul` (D-123, D-132): Gemini decisions (domyślnie) | Drex Max (opt-in) | none
  │         P(tak) ≥ 0,75 · max 30; allowlista Gemini: gemini-decision-1, liquid/d1.2, clef-flash
  ├─ Cohere `rerank-5-pro` na ocalałych ─► top 5
  ├─ kontekst LLM: top 5 + sekcja-rodzic (small-to-big, D-102)
  └─ google/gemini-3.8-flash ───────────► odpowiedź z cytatami [n] albo „nie wiem”

Opcjonalne etapy (#235, D-126) — flagi w `pipeline.agent`, **domyślnie off**
(SimplyBot bez `pipeline` ich nie włącza):
  AG-02 `search_loop` (sufficiency → refine, ≤3) · AG-03 `verify_grounding`
```

Warm-up przy starcie (#231): spaCy/BM25, ping Qdrant, OpenRouter, jeden mały embed.
Miękki budżet search 2 s (flaga, bez twardego cut). OPS-02: restore kolekcji przez
alias (`docs/qdrant-restore.md`). QA-17 w CI: hit@5 ≥ 0,75 i recall@5 ≥ 0,75.

Wszystkie modele idą przez OpenRouter, bez lokalnych modeli (D-44). Każdy etap
zapisuje swoją listę kandydatów (ID, rank, score) w trace'ie, a ten trace
zasila ewaluację (sekcja 3).

### Jak robimy RRF

Reciprocal Rank Fusion łączy dwie listy po **pozycjach**, a nie po score'ach. Dzięki
temu nie trzeba porównywać score'u BM25 ze score'em cosinusowym:

```
RRF(d) = Σ_listy  w_lista / (k + rank_lista(d))      rank liczony od 1, brak na liście = 0
```

- `k = 60` (wartość standardowa) wygładza przewagę pierwszych pozycji. Wagi
  `w_bm25 = w_knn = 1` na start.
- Dokument wysoko na obu listach wygrywa. Dokument tylko na jednej liście nadal
  może wejść do top 30.
- **Liczymy RRF w kodzie, nie w Qdrant.** Qdrant ma fuzję w Query API
  (prefetch + `rrf`), ale zwraca wtedy tylko wynik po fuzji. Pobieramy obie
  listy jednym zapytaniem batch i łączymy je w ok. 10 liniach Pythona. Dzięki
  temu w trace'ie są pozycje z BM25 i kNN osobno, a wagi i `k` da się stroić w
  benchmarku. Koszt: tyle samo, co prefetch w Qdrant.
- Parametry do strojenia w benchmarku: `k`, wagi list, limit list (50), wielkość
  wyjścia (30).

### Decider (Gemini Decisions / Drex Max) → Cohere

- Decider dostaje stan „pytanie + 30 fragmentów (klucz = ID fragmentu)” i
  pytania `noul` (batch). Odpada wszystko z P(tak) < 0,75 (D-77).
  Domyślnie `google/gemini-decision-1` (Decisions API, D-132); w ustawieniach lejka
  (D-123) można wybrać `nace-ai/drex-max-v2` (Drex Max, opt-in) albo wyłączyć filtr (`none`).
- **Cohere `rerank-5-pro`** rankuje ocalałych → top 5. Gdy nie przejdzie nikt,
  Ragger odpowiada „nie wiem” bez LLM (Q-25).
- Awarie: timeout/brak klucza → `drex_skipped` / `gemini_decisions_skipped`
  (Cohere na top 30 RRF). Cohere fail → kolejność decider/RRF + `rerank_skipped`.

## 2. Golden case

```yaml
id: table_lookup-pko-toip-02-dzial-i-rachunki-oszczednosciowo-rozliczeniowe-oraz-karty-debetowe-w-f-001
query: "Ile kosztuje wypłata z bankomatu za granicą kartą do PKO Konta za Zero?"
groups: [banki-toip]
query_class: retrieve               # etykieta routera (sekcja 6, RT-03)
kind: table_lookup                  # co pytanie sprawdza (D-106)
expected_evidence:                  # po dokumencie, stronie i cytacie — nie po chunk_id
  - doc: "pko-toip-02-dzial-i-rachunki-oszczednosciowo-rozliczeniowe-oraz-karty-debetowe-w-f"
    page: 4                         # id dokumentu z bench/corpus/manifest.yaml
    quote: "Wypłata gotówki z bankomatu za granicą"
expected_facts: ["3% wartości transakcji", "min. 10 zł"]   # przykład formatu, nie fakt z PDF
reference_answer: "3% wartości wypłaty, nie mniej niż 10 zł."
must_abstain: false
tags: [fees, table]
```

`kind`: `table_lookup` (wartość z tabeli), `prose` (zasada z regulaminu),
`comparison` (dwa banki, dowody z ≥2 banków), `colloquial` (potoczne pytanie jak
w rozmowie głosowej), `multi_hop` (≥2 dowody), `abstain` (brak odpowiedzi w
korpusie, wtedy `must_abstain: true` i puste dowody/fakty). Docelowy rozkład
generatora: ok. 23/20/14/17/11/15%. Pole `doc` to `id` dokumentu z
`bench/corpus/manifest.yaml`.

Walidator (`cd bench && uv run ragger-bench validate <plik>`, D-105) sprawdza
schemat, unikalne `id` i pytania, dokument i stronę w manifeście oraz to, że
cytat **dosłownie** występuje na wskazanej stronie po normalizacji tekstu
(D-107: wielkość liter, spacje, przeniesienia, `|` tabel; bez lematów).

Fragment uznajemy za trafiony, gdy pochodzi z dokumentu z `expected_evidence`,
pokrywa wskazaną stronę i zawiera cytat (dopasowanie znormalizowane: lematy,
spacje, wielkość liter). Dzięki temu golden set przeżywa zmianę chunkingu.

## 3. Ślad dowodu przez etapy

Dla każdego golden case'u i każdego etapu zapisujemy, **czy i na której
pozycji** jest oczekiwany fragment:

| Etap | Pytanie | Zapis w trace'ie |
|---|---|---|
| BM25 | Czy słowa kluczowe go znalazły? | `hit_bm25`, `rank_bm25` |
| kNN | Czy embedding go znalazł? | `hit_knn`, `rank_knn` |
| RRF | Czy przetrwał fuzję do top 30? | `hit_rrf`, `rank_rrf` |
| Drex Max | Czy model decyzyjny go przepuścił? Z jakim P(tak)? | `hit_drex`, `p_drex` |
| Cohere | Na którym miejscu ustawił go reranker? | `hit_rerank`, `rank_rerank` |
| Kontekst LLM | Czy trafił do 5 fragmentów wysłanych do LLM? | `hit_context` |
| Odpowiedź | Czy LLM go zacytował i podał oczekiwane fakty? | `cited`, `facts_covered` |

Raport pokazuje **lejek**: na jakim etapie dobry fragment „ginie”. Przykład:
„w 12 z 80 case'ów fragment był w BM25, ale Drex Max go odrzucił” to od razu
wskazówka, że trzeba stroić próg albo prompt `noul`.

## 4. Metryki per etap

### Deterministyczne (bez LLM, w każdym przebiegu, także w CI)

| Metryka | BM25 | kNN | RRF | Drex Max | Cohere | Kontekst LLM |
|---|---|---|---|---|---|---|
| hit@1 / hit@5 / hit@10 | ✓ | ✓ | ✓ | — | ✓ | ✓ (hit@5) |
| recall@k (wszystkie dowody case'u) | ✓ | ✓ | ✓ | ✓ (przepuszczone) | ✓ | ✓ |
| MRR, nDCG@10 | ✓ | ✓ | ✓ | — | ✓ | — |
| precyzja filtra (odrzucone złe / wszystkie odrzucone) | — | — | — | ✓ | — | — |
| latencja p50/p95, koszt | ✓ | ✓ | — | ✓ | ✓ | ✓ (LLM) |

### LLM-judge: RAGAS i DeepEval (pełny przebieg, ręcznie lub w nocy)

| Metryka | Biblioteka | Liczona na |
|---|---|---|
| context precision / context recall | RAGAS | każdej liście kandydatów: BM25 top 10, kNN top 10, RRF top 10, po Drex Max, po Cohere top 5 |
| contextual relevancy / precision / recall | DeepEval | to samo, jako drugi niezależny sędzia |
| faithfulness | RAGAS + DeepEval | odpowiedź vs kontekst LLM |
| answer relevancy / response relevancy | RAGAS + DeepEval | odpowiedź vs pytanie |
| factual correctness | RAGAS | odpowiedź vs `reference_answer` / `expected_facts` |
| hallucination | DeepEval | odpowiedź vs kontekst |
| trafność „nie wiem” | własna | case'y `must_abstain` |

Metryki kontekstowe na każdym etapie kosztują wywołania sędziego: ok. 5 list ×
2 biblioteki × 80 case'ów na przebieg. Dlatego w CI chodzą tylko metryki
deterministyczne i metryki odpowiedzi na podzbiorze, a pełny zestaw ręcznie albo
nocą. Sędziowie mają przypiętą wersję i temperaturę 0. Przed użyciem kalibrujemy
ich na 20 ręcznie ocenionych case'ach (QA-11).

### Werdykt (D-38: osobno każdy etap)

Każda metryka ma tolerancję względem baseline'u z `main`. **REGRESJA**, gdy
którakolwiek metryka deterministyczna spadnie poniżej tolerancji albo ≥3
case'y przejdą z „dobrze” na „źle” na dowolnym etapie. Raport wymienia te
case'y i etap, na którym się zepsuły.

## 5. Langfuse — jak używamy (Cloud)

| Funkcja Langfuse | Zastosowanie w Raggerze |
|---|---|
| **Tracing** | Jedno zapytanie = trace; span na etap (BM25, kNN, RRF, Drex Max, Cohere, LLM) z listą kandydatów, czasem i kosztem. Metadane: wersja konfiguracji, wersje promptów, grupy, `trace_id` zwracany w API. |
| **Scores** | Na trace'ie i spanach: flagi `hit_*` / `rank_*` z sekcji 3, metryki z sekcji 4, kciuk 👍/👎 z UI, oceny sędziów online. |
| **Datasets** | `golden-v<N>` synchronizowany z `bench/golden/*.yaml` (repo jest źródłem, D-39). Każdy item ma `expected_evidence` i `reference_answer` w polu expected output. |
| **Experiments (dataset runs)** | Każdy przebieg `ragger bench` = eksperyment z nazwą konfiguracji (np. `rrf-k60__drex-0.5__cohere-fast__answer@staging`). Porównanie dwóch eksperymentów w UI Langfuse = przegląd regresji case po case'ie. |
| **Prompt management** | Prompty `answer`, `drex_noul`, `router`, `query_rewrite`, sędziowie. Etykiety `staging`/`production`, a wersja promptu przypięta do trace'u. |
| **LLM-as-a-judge (online)** | Sędzia faithfulness i „czy odpowiedź opiera się na dokumentach” na próbce ok. 10% prawdziwych zapytań; score w trace'ie. |
| **Annotation queues** | (1) weryfikacja kandydatów do golden setu wygenerowanych przez LLM, (2) odpowiedzi z 👎, (3) case'y, w których sędziowie się nie zgadzają. |
| **Dashboards** | Latencja i koszt per etap, odsetek fallbacków, rozkład P(tak) z Drex Max, odsetek „nie wiem”, trend score'ów online. |

Promptfoo: testy macierzowe promptów (`answer`, `drex_noul`) na golden secie z
promptami pobieranymi z Langfuse (`langfuse://answer@staging`) i providerem HTTP
Raggera. Wyniki ogląda się w `promptfoo view`, a werdykt pipeline'u daje
`ragger bench`.

## 6. Router zapytań (bramka w MVP, decomposition w P1)

Decyzje: D-62, D-63, Q-22–Q-24, zmienione przez D-91 (`chitchat` = `refuse`, więc 4 klasy). Każda klasa, która szuka, używa **tej samej
ścieżki** BM25 ‖ kNN → RRF → Drex Max → Cohere. Router nie zmienia sposobu
wyszukiwania, decyduje tylko, *czy* i *ile razy* szukać.

| Klasa | Przykład | Co robimy |
|---|---|---|
| `retrieve` | „Ile kosztuje przelew krajowy?” | Zwykły pipeline |
| `decompose` | „Podaj liczbę kont w banku i jaka jest jutro pogoda” | P1: maks. 3 podpytania, każde z własną klasą i pełnym pipeline'em, odpowiedź w sekcjach. W MVP traktowane jak `retrieve` |
| `clarify` | „A ile to kosztuje?” (bez historii) | LLM grzecznie pyta, w czym pomóc; bez wyszukiwania |
| `refuse` | „Jaka będzie pogoda?”, „Cześć, jak się masz?” | Przyjazny komunikat, że pomagamy w pytaniach o dokumenty; bez wyszukiwania i bez LLM |

Klasyfikacja to jedno wywołanie **Drex Max `choice`** z opisem klas, a reguły
łapią oczywistości. Przy niskiej pewności domyślnie `retrieve`. Trafność
routera mierzymy na `query_class` z golden setu (RT-03).

SimplyBot ma osobny router intencji bankowych. Do Raggera woła `/v1/search`
oraz `/v1/answer` ze `style: voice` (F3; kontrakt `docs/api/voice-channel.md`),
auth `Authorization: Bearer` (API-04). D-71/D-75 historycznie opisywały bota
głównie jako klienta `/search`; kanał głosowy używa też `/answer` (D-29, Q-30).

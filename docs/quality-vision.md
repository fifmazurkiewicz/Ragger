# Ragger — pipeline, ewaluacja etap po etapie i Langfuse

Status: wizja po decyzjach z 2026-11-28 (rejestr decyzji: `docs/vision.md`,
otwarte pytania: `docs/open-questions.md`).

## 1. Pipeline zapytania (stan decyzji)

```
zapytanie + grupy
  │
  ├─ (P1) router zapytań ──► ścieżka (sekcja 6)
  │
  ├─ BM25 (sparse, lematy spaCy)      top 50 ┐
  ├─ kNN (dense, baai/bge-m3)         top 50 ┤  jedno zapytanie batch do Qdrant, filtr ACL
  │                                          ▼
  ├─ RRF w kodzie Raggera  ──────────────► top 30 kandydatów
  ├─ Drex Max `noul` na kandydata ───────► wszyscy z P(tak) ≥ próg (min 5, max 30)
  ├─ Cohere rerank-5-fast na WSZYSTKICH ocalałych ─► ranking
  ├─ kontekst LLM: top 5 po Cohere
  └─ google/gemini-3.8-flash ───────────► odpowiedź z cytatami [n] albo „nie wiem”
```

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

### Drex Max → Cohere

- Drex Max dostaje stan „pytanie + 30 fragmentów (klucz = ID fragmentu)” i
  30 pytań `noul` w jednym wywołaniu. Odpada wszystko z P(tak) < próg
  (start 0,5, kalibracja na golden secie).
- **Cohere rankuje wszystkich, którzy przeszli przez Drex Max**, bez sztywnego
  „top 10”. Jeśli przejdzie mniej niż 5, dobieramy do 5 najlepszych po P(tak),
  żeby reranker zawsze miał materiał.
- Awarie: gdy Drex Max nie odpowie w budżecie czasu, pomijamy filtr (Cohere na
  top 30). Gdy nie odpowie Cohere, używamy kolejności Drex Max albo RRF. Każdy
  taki fallback jest oznaczony w trace'ie.

## 2. Golden case

```yaml
id: fees-atm-abroad-001
query: "Ile kosztuje wypłata z bankomatu za granicą kartą debetową?"
groups: [banki-toip]
query_class: lookup                 # etykieta dla routera (P1)
expected_evidence:                  # po dokumencie, stronie i cytacie — nie po chunk_id
  - doc: "toip-bank-a-2026.pdf"
    page: 4
    quote: "Wypłata gotówki z bankomatu za granicą"
expected_facts: ["3% wartości transakcji", "min. 10 zł"]
reference_answer: "3% wartości wypłaty, nie mniej niż 10 zł."
must_abstain: false
tags: [fees, table]
```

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

## 6. Router zapytań i klasy (propozycja, P1)

**Po co:** różne typy pytań potrzebują innej strategii wyszukiwania. Pytanie o
konkretną opłatę najlepiej łapie BM25 na liczbach i nazwach z tabeli. Pytanie
„jak zrobić X” najlepiej łapie kNN na większych sekcjach. Pytanie
porównujące dwa banki trzeba rozbić na dwa wyszukiwania. Jedna ścieżka dla
wszystkich to kompromis.

**Klasa zapytania** to typ potrzeby informacyjnej, nie temat (nie „karty” czy
„kredyty”, bo tematy załatwiają grupy i filtry). Proponowane klasy:

| Klasa | Przykład | Ścieżka |
|---|---|---|
| `lookup` | „Ile kosztuje przelew natychmiastowy w banku A?” | Waga BM25 ↑ (liczby, nazwy), preferencja chunków-tabel, kontekst top 3 |
| `procedural` | „Jak zastrzec kartę w aplikacji?” | Waga kNN ↑, sąsiednie chunki tej samej sekcji dołączane do kontekstu |
| `comparison` | „Który bank ma tańsze prowadzenie konta?” | Rozbicie na podzapytania per encja (bank / produkt), wyszukiwanie osobno, kontekst złożony |
| `overview` | „Co jest w regulaminie konta?” / „Jakie mam dokumenty o kartach?” | Wyszukiwanie po metadanych i nagłówkach dokumentu, odpowiedź jako lista, bez syntezy szczegółów |
| `clarify` | „A ile to kosztuje?” (bez kontekstu) | Bez wyszukiwania: prośba o doprecyzowanie |
| `out_of_scope` | „Jaka będzie pogoda?” | Bez wyszukiwania i bez LLM: grzeczna odmowa |

**Jak klasyfikujemy:** jedno wywołanie **Drex Max `choice`** (ten sam model, który
już filtruje kandydatów, ok. 0,25 s), z opisem każdej klasy w `criteria`.
Przy pewności poniżej progu wybieramy **bezpieczną ścieżkę domyślną**
(obecny pipeline hybrid), a nie drugie wywołanie LLM. Reguły przed
modelem łapią tylko oczywistości (puste zapytanie, jedno słowo).

**Wdrożenie stopniowe:** najpierw router tylko loguje klasę (bez zmiany ścieżki),
a benchmark mierzy trafność klasy na `query_class` z golden setu. Każdą ścieżkę
włączamy, dopiero gdy benchmark pokaże zysk na jej klasie bez regresji gdzie
indziej. Kolejność: `out_of_scope` i `clarify` (oszczędzają koszt) → `lookup` →
`comparison` → `procedural` → `overview`.

SimplyBot ma osobny router intencji bankowych (flow vs Ragger vs eskalacja).
Do Raggera wysyła zapytanie i grupy, a Ragger routuje sam (D-34).

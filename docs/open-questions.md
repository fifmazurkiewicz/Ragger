# Ragger — otwarte pytania (kolumna Decisions)

Kanoniczne źródło pytań czekających na decyzję. Tablica pokazuje je w kolumnie
**Decisions**. Odpowiedź zapisana z tablicy (`python scripts/roadmap_server.py`)
zmienia status na `Rozstrzygnięte`, uzupełnia **Odpowiedź** i dopisuje decyzję
do `docs/vision.md` (sekcja „Kluczowe decyzje”).

Format: `## Q-NN · tytuł`, pola `- Zakres:` (MVP/P1), `- Obszar:`, `- Status:`,
akapity `**Biznes:**` i `**Technika:**`, lista opcji `N. **Etykieta** — opis`
(rekomendowana z dopiskiem „(rekomendowane)”), `**Odpowiedź:**`.

## Q-01 · Co dokładnie wchodzi w MVP, a co w P1?
- Zakres: MVP
- Obszar: Zakres
- Status: Rozstrzygnięte

**Biznes:** Na pokazówce najważniejsze jest, żeby wrzucić PDF, zadać pytanie i zobaczyć trafną odpowiedź z cytatami. Uprawnienia i integracje robią wrażenie dopiero, gdy rdzeń działa. Wąskie MVP to szybciej coś do pokazania.

**Technika:** Najdłużej trwają ingest (Docling) i jakość wyszukiwania. Grupy i ACL dotykają każdego zapytania do Qdrant, więc filtr warto zaprojektować od razu, nawet jeśli UI grup wejdzie później.

1. **Rdzeń + logowanie (rekomendowane)** — MVP: login, upload PDF, hybrid + rerank, `/search` i `/answer` ze streamingiem, playground. P1: grupy i ACL w UI, klucze API, SimplyBot, MCP, agentic, bramka benchmarku. Pole ACL w Qdrant od pierwszego dnia.
2. **Rdzeń + uprawnienia** — jak wyżej, ale prywatne i grupowe dokumenty oraz panel admina już w MVP. P1: klucze API, MCP, agentic.
3. **Pełny zakres** — MVP = wszystko z roadmapy oprócz agentic. Dłużej do pierwszego pokazu.

**Odpowiedź:** opcja 1: Rdzeń + logowanie (2026-11-28)

## Q-02 · Jaki korpus na MVP?
- Zakres: MVP
- Obszar: Dane
- Status: Rozstrzygnięte

**Biznes:** Demo musi odpowiadać na pytania, które ktoś naprawdę zada („ile kosztuje wypłata z bankomatu za granicą?”). Za duży korpus wydłuża ingest i utrudnia ocenę jakości.

**Technika:** Rag_benchmark ma scraper TOiP 10 banków, ale część linków do PDF mogła się zdezaktualizować, więc trzeba je sprawdzić. TOiP to gęste tabele, czyli najtrudniejszy przypadek dla chunkingu.

1. **TOiP 3 banków (rekomendowane)** — np. PKO BP, mBank, ING, segment indywidualny. Szybki ingest, porównania między bankami w pytaniach.
2. **TOiP wszystkich 10 banków** — pełny scraper; więcej treści, dłuższy ingest i więcej martwych linków.
3. **TOiP 3 banków + FAQ fikcyjnego banku** — dochodzą pytania opisowe (karty, logowanie) przydatne dla SimplyBot.

**Odpowiedź:** własna: Zaczynamy od PDF; nie ma z góry ustalonego korpusu — użytkownik sam wrzuca i indeksuje dokumenty, które chce przeszukiwać (TOiP tylko jako przykładowe dane do testów). (2026-11-28)

## Q-03 · Jak budujemy golden set do benchmarku?
- Zakres: MVP
- Obszar: Jakość
- Status: Rozstrzygnięte

**Biznes:** Bez zestawu pytań z wzorcowymi odpowiedziami nie da się uczciwie powiedzieć, że wyszukiwanie jest dobre. To argument na pokazie.

**Technika:** Pytania generowane przez LLM z chunków są szybkie, ale bywają za łatwe, bo powtarzają słowa z tekstu. Ręczna weryfikacja ~50–150 par to kilka godzin.

1. **LLM generuje, Ty weryfikujesz (rekomendowane)** — ~150 kandydatów z chunków, akceptacja w playgroundzie, cel ~80 zweryfikowanych par.
2. **Ręcznie ~50 pytań** — wolniej, ale realistyczne pytania i parafrazy.
3. **Tylko oceny z playgroundu** — golden set rośnie przy używaniu; na start brak twardej metryki.

**Odpowiedź:** opcja 1: LLM generuje, Ty weryfikujesz (2026-11-28)

## Q-04 · Domyślny BM25 dla polskiego w MVP (zanim zdecyduje benchmark)
- Zakres: MVP
- Obszar: Wyszukiwanie
- Status: Rozstrzygnięte

**Biznes:** Polska fleksja („karta/karty/kartą”) bez normalizacji psuje dopasowanie słów kluczowych, czyli dokładnie to, po co jest BM25 obok kNN.

**Technika:** Lematyzacja spaCy (`pl_core_news`) jest dokładna, ale wolniejsza przy ingeście. Stemmer jest szybki, ale mniej precyzyjny. Sparse z bge-m3 wymaga lokalnego modelu ~2 GB. Wszystkie trzy warianty i tak trafią do benchmarku (D-07).

1. **Lematyzacja spaCy + BM25 (rekomendowane)** — przewidywalne i łatwe do debugowania w playgroundzie (widać lematy).
2. **Stemmer + BM25** — najszybszy start.
3. **Sparse bge-m3** — bez własnego BM25, mniej kontroli.

**Odpowiedź:** opcja 1: Lematyzacja spaCy + BM25 (2026-11-28)

## Q-05 · Jak przetwarzamy ingest w tle?
- Zakres: MVP
- Obszar: Architektura
- Status: Rozstrzygnięte

**Biznes:** Upload dużego PDF nie może blokować UI. Użytkownik ma widzieć postęp (parsowanie, chunking, indeksowanie).

**Technika:** Docling na CPU potrafi parsować PDF dziesiątki sekund do minut. Lokalnie nie potrzebujemy Redisa ani Celery, wystarczy kolejka w procesie z tabelą jobów w SQLite. Przy restarcie przerwany job zostaje wznowiony albo oznaczony jako błąd.

1. **Kolejka w procesie + tabela jobów SQLite (rekomendowane)** — zero dodatkowych serwisów, postęp przez SSE.
2. **Osobny worker + Redis (arq)** — bliżej produkcji, dodatkowy kontener.
3. **Synchronicznie** — najprostsze, UI czeka; tylko dla małych plików.

**Odpowiedź:** opcja 1: Kolejka w procesie + tabela jobów SQLite (2026-11-28)

## Q-06 · Docling i OCR w MVP
- Zakres: MVP
- Obszar: Dane
- Status: Rozstrzygnięte

**Biznes:** TOiP są cyfrowymi PDF-ami, więc OCR zwykle niepotrzebny. Testy Docling + LLM + OCR chciałeś robić jako warianty (D-06).

**Technika:** OCR wydłuża ingest kilkukrotnie i dokłada modele. Parsowanie tabel przez LLM vision jest najdokładniejsze, ale płatne per strona.

1. **Docling bez OCR, OCR jako wariant (rekomendowane)** — szybki domyślny ingest; OCR i LLM vision jako warianty w benchmarku (P1).
2. **Docling z OCR zawsze** — działa też na skanach, wolniej.
3. **Docling + LLM do tabel** — LLM poprawia tylko tabele; lepsza jakość TOiP, koszt.

**Odpowiedź:** opcja 1: Docling bez OCR, OCR jako wariant (2026-11-28)

## Q-07 · Gdzie liczy się reranker?
- Zakres: MVP
- Obszar: Wyszukiwanie
- Status: Rozstrzygnięte

**Biznes:** Reranker daje zwykle największy skok trafności, ale dokłada opóźnienie, a dla voicebota liczy się każde 100 ms.

**Technika:** bge-reranker-v2-m3 lokalnie na CPU/MPS Maca dla ~30 kandydatów: opóźnienie do zmierzenia (rząd setek ms). Cohere Rerank przez API jest szybkie, ale płatne i treść wychodzi na zewnątrz.

1. **Lokalnie bge-reranker-v2-m3 (rekomendowane)** — darmowe i offline; pomiar latencji w benchmarku, ewentualnie mniej kandydatów.
2. **Mniejszy lokalny cross-encoder** — szybciej, niższa jakość dla PL.
3. **Cohere Rerank API** — najmniej pracy, koszt i dane na zewnątrz.

**Odpowiedź:** własna: Na razie wszystko przez API OpenRoutera (bez lokalnych modeli): reranking LLM-em (listwise, jak adapter openrouter w Rag_benchmark) albo natywny endpoint rerank, jeśli OpenRouter go udostępnia — do sprawdzenia przy IDX-05. Lokalny bge-reranker-v2-m3 tylko jako kandydat w benchmarku. (2026-11-28)

## Q-08 · Domyślny model odpowiedzi (OpenRouter)
- Zakres: MVP
- Obszar: Generowanie
- Status: Rozstrzygnięte

**Biznes:** Odpowiedź ma być po polsku, krótka, z cytatami i z „nie wiem”, gdy brak dowodów. Pod voicebota liczy się czas do pierwszego tokenu.

**Technika:** Model jest konfigurowalny per zapytanie, więc chodzi o domyślny. Szybkie modele klasy „mini/flash/haiku” wystarczą przy dobrym kontekście; mocniejsze przydają się w trybie agentic.

1. **Szybki model domyślnie, mocny opcjonalnie (rekomendowane)** — np. Claude Haiku jako domyślny, mocniejszy model wybierany w playgroundzie i w agentic.
2. **Zawsze mocny model** — najlepsza jakość, wolniej i drożej.
3. **Najtańszy model** — minimalny koszt; ryzyko słabszego polskiego i halucynacji.

**Odpowiedź:** własna: Domyślnie Gemini 3.8 Flash przez OpenRouter; dokładne ID modelu do potwierdzenia w katalogu OpenRouter; model zmienialny per zapytanie. (2026-11-28)

## Q-09 · Jak Ragger łączy się z Rag_benchmark?
- Zakres: P1
- Obszar: Jakość
- Status: Rozstrzygnięte

**Biznes:** Benchmark ma mierzyć dokładnie to, co pokazujemy, a nie osobną kopię pipeline'u.

**Technika:** Rag_benchmark ma własny pipeline i UI (repo prywatne). Adapter HTTP zostawia go bez zmian w architekturze. Przeniesienie do Raggera daje jedno repo, ale dwa UI się dublują.

1. **Adapter HTTP w Rag_benchmark (rekomendowane)** — benchmark woła `/search` i `/answer` Raggera; warianty pipeline'u przez parametry zapytania.
2. **Moduł benchmarku w Raggerze** — metryki i golden set w tym repo, bez Rag_benchmark.
3. **Wspólna biblioteka komponentów** — Ragger importuje adaptery z Rag_benchmark; najmocniejsze sprzężenie.

**Odpowiedź:** własna: Na razie benchmark nie będzie osobną aplikacją; forma (moduł w Raggerze, CLI, integracja z Rag_benchmark) do omówienia w kolejnych krokach — patrz Q-13. (2026-11-28)

## Q-10 · Kto może wrzucać dokumenty do grupy?
- Zakres: P1
- Obszar: Uprawnienia
- Status: Rozstrzygnięte

**Biznes:** Grupami zarządza tylko admin (D-03), ale nie ustaliliśmy, kto dodaje dokumenty grupowe.

**Technika:** Rola w członkostwie (member/editor) to jedno pole w tabeli i jeden warunek przy uploadzie.

1. **Każdy członek grupy (rekomendowane)** — członek wrzuca dokumenty do swoich grup; admin może usuwać.
2. **Tylko admin** — pełna kontrola, user ma tylko prywatne dokumenty.
3. **Rola edytor w grupie** — admin nadaje wybranym członkom prawo uploadu.

**Odpowiedź:** opcja 1: Każdy członek grupy (2026-11-28)

## Q-11 · Układ repozytorium
- Zakres: MVP
- Obszar: Architektura
- Status: Rozstrzygnięte

**Biznes:** Jedna komenda do uruchomienia całości to dobra pokazówka.

**Technika:** Backend (Python/uv) i frontend (React/Vite) w jednym repo, wspólny docker-compose i jedno CI z dwoma jobami.

1. **Monorepo `backend/` + `frontend/` (rekomendowane)** — jedno `docker compose up`, wspólna roadmapa.
2. **Frontend serwowany przez FastAPI** — build Vite kopiowany do backendu, jeden proces w runtime.
3. **Osobne repo na frontend** — niezależne wydania, więcej koordynacji.

**Odpowiedź:** opcja 1: Monorepo `backend/` + `frontend/` (2026-11-28)

## Q-12 · Format cytatów w odpowiedzi
- Zakres: MVP
- Obszar: Generowanie
- Status: Rozstrzygnięte

**Biznes:** Cytat ma pozwolić sprawdzić odpowiedź jednym kliknięciem w playgroundzie, a w głosie nie przeszkadzać.

**Technika:** Numerowane odnośniki mapują się na listę fragmentów w strumieniu. Voicebot je pomija albo zamienia na „według taryfy banku X”.

1. **Numery [1] + lista źródeł z dokumentem i stroną (rekomendowane)** — w UI klikalne, podświetlają fragment; SimplyBot dostaje osobne pole `sources`.
2. **Cytat dosłowny w tekście** — fragment wklejony w odpowiedź; dłuższe odpowiedzi.
3. **Tylko lista źródeł pod odpowiedzią** — bez przypisania zdań do źródeł.

**Odpowiedź:** opcja 1: Numery [1] + lista źródeł z dokumentem i stroną (2026-11-28)

## Q-13 · Gdzie jest kanoniczny golden set?
- Zakres: MVP
- Obszar: Jakość
- Status: Rozstrzygnięte

**Biznes:** Golden set (50–100 przypadków) to umowa, co znaczy „Ragger działa”. Musi być wersjonowany i przeglądalny, żeby dało się powiedzieć, która wersja dała wynik X.

**Technika:** Promptfoo pobiera prompty z Langfuse, ale nie znalazłem potwierdzenia, że czyta datasety Langfuse. Langfuse daje eksperymenty i kolejkę adnotacji na datasetach. Repo daje review w PR i historię w gicie. Szczegóły w `docs/quality-vision.md`.

1. **YAML w repo + sync do Langfuse i promptfoo (rekomendowane)** — `bench/golden/*.yaml` w gicie; skrypt tworzy dataset w Langfuse i testy promptfoo. Zmiany przez PR.
2. **Dataset w Langfuse jako źródło** — edycja w UI Langfuse, eksport do repo i promptfoo skryptem.
3. **Tylko w promptfoo** — testy YAML promptfoo; bez eksperymentów w Langfuse.

**Odpowiedź:** opcja 1: YAML w repo + sync do Langfuse i promptfoo (2026-11-28)

## Q-14 · Langfuse: self-hosted czy Cloud?
- Zakres: MVP
- Obszar: Infrastruktura
- Status: Rozstrzygnięte

**Biznes:** Ragger to lokalna pokazówka (D-17). Dokumenty są publiczne albo fikcyjne, więc ryzyko wysłania trace'ów do chmury jest małe, ale samodzielność lokalnego demo też ma wartość.

**Technika:** Langfuse v3 self-hosted przez docker-compose to ok. 6 kontenerów (web, worker, Postgres, ClickHouse, Redis, MinIO) i kilka GB RAM. Darmowy self-hosted ma prompt management, datasety, eksperymenty, LLM-judge i adnotacje. Cloud ma darmowy plan z limitem zdarzeń.

1. **Self-hosted w docker-compose Raggera (rekomendowane)** — wszystko lokalnie, zgodnie z D-17; profil compose `obs`, który można wyłączyć.
2. **Langfuse Cloud (darmowy plan)** — zero infrastruktury; trace'y i prompty u dostawcy.
3. **Self-hosted, ale osobny compose** — Langfuse współdzielony przez Ragger i SimplyBot.

**Odpowiedź:** opcja 2: Langfuse Cloud (darmowy plan) (2026-11-28)

## Q-15 · Kryteria werdyktu „poprawa / regresja”
- Zakres: MVP
- Obszar: Jakość
- Status: Rozstrzygnięte

**Biznes:** Werdykt ma być jednoznaczny i zrozumiały: zmiana przechodzi albo nie, i wiadomo dlaczego.

**Technika:** Metryki retrieval (recall, MRR, nDCG) są deterministyczne. Ocena odpowiedzi przez LLM-judge ma szum, więc twarda bramka powinna stać na retrievalu, a odpowiedzi wymagają tolerancji.

1. **Tolerancje per etap + przypadki, które się zmieniły (rekomendowane)** — regresja, gdy metryka spadnie poniżej tolerancji albo ≥3 przypadki przejdą z „dobrze” na „źle”; raport wymienia te przypadki.
2. **Jeden zbiorczy wynik** — ważona średnia metryk z progiem; prościej, mniej informacji.
3. **Tylko LLM-judge odpowiedzi** — ocena końcowej odpowiedzi; nie wskazuje, który etap zawiódł.

**Odpowiedź:** opcja 1: Tolerancje per etap + przypadki, które się zmieniły (2026-11-28)

## Q-16 · Co rozumiemy przez „Basal”?
- Zakres: MVP
- Obszar: Wyszukiwanie
- Status: Rozstrzygnięte

**Biznes:** „Basal” ma posłużyć do routingu zapytań i jako etap przed rerankerem albo zamiast niego, w Raggerze i w SimplyBot.

**Technika:** Nie znalazłem narzędzia o tej nazwie. Najbliższe dopasowania to: (a) mały model (np. baza Qwen3-0.6B, ModernBERT) jako klasyfikator i router, (b) modele BAAI (bge-m3, bge-reranker) jako szybki etap rankingu, (c) konkretny produkt, którego nie znam. Wpisz nazwę lub link w polu „Inna odpowiedź”.

1. **Mały, szybki model jako klasyfikator (rekomendowane)** — router zapytań i filtr trafności przed rerankerem; start od embeddingów + małego LLM, później fine-tune.
2. **Modele BAAI (bge)** — bge-m3 jako sparse/dense i bge-reranker jako tańszy etap rankingu.
3. **Konkretne narzędzie** — podam nazwę/link w polu „Inna odpowiedź”.

**Odpowiedź:** własna: Basal (https://basal.si5.pl, github.com/rkinas/basal, Apache 2.0): lokalny model decyzyjny PL/EN (rodzina basal-2.0 na bazie Bielika: mini 1.5B, 4.5B, max 11B), serwer basal-serve z endpointami /v1/decisions i /v1/basal oraz MCP. Zwraca wybór z opcji podanych w zapytaniu, z prawdopodobieństwami i skalibrowaną pewnością; NIE generuje tekstu i NIE jest klasycznym rerankerem. W Mac działa przez MLX/MPS. (2026-11-28)

## Q-17 · Router zapytań: jak klasyfikujemy?
- Zakres: P1
- Obszar: Wyszukiwanie
- Status: Rozstrzygnięte

**Biznes:** Router ma kierować pytania na strategię wyszukiwania, która najlepiej do nich pasuje, bez dokładania odczuwalnego opóźnienia. Pomyłka routera daje słabszą odpowiedź, a nie błędną akcję, więc przy niepewności wystarczy bezpieczna ścieżka domyślna.

**Technika:** Drex Max już działa w pipeline (filtr kandydatów), a pojedyncze `choice` to ok. 0,25 s i ułamek centa. Klasyfikator na embeddingach wymaga zebranych przykładów. LLM daje +0,5–1 s. Szczegóły w `docs/quality-vision.md` §6.

1. **Reguły + Drex Max `choice`, przy niskiej pewności ścieżka domyślna (rekomendowane)** — reguły łapią oczywistości (puste, jedno słowo), resztę klasyfikuje Drex Max z opisem klas; najpierw tylko logowanie, ścieżki włączane po zysku w benchmarku.
2. **Sam LLM (Gemini Flash) ze structured output** — elastyczniej (może od razu przepisać zapytanie), wolniej i drożej.
3. **Bez routera w P1** — jedna ścieżka dla wszystkich; router dopiero, gdy benchmark pokaże klasy z wyraźnie słabszymi wynikami.

**Odpowiedź:** własna: Query router ma mieć aktualnie 3 klasy - decomposition jako pytania które zawierają wiele intencji user np. podaj mi liczbę kont w banku oraz podaj mi jaka jest jutro pogoda. Wyszukiwarka musi znaleźć te dwie intencje w dokumentach tj. rozbić na poszczególne zapytania (agentic rag) pytanie o różnych tematykach - to jeszcze możemy przegadać. Kolejna klasa to zwykle retrieve - user zadał pytanie np. ile kosztuje przelew krajowy? robimy zwykły flow wyszukirki oraz klasa taka zwykła rozmowa jak emo (2026-11-28)

## Q-18 · Klasy zapytań w Raggerze
- Zakres: P1
- Obszar: Wyszukiwanie
- Status: Rozstrzygnięte

**Biznes:** Klasa zapytania to **typ potrzeby informacyjnej**, a nie temat. Tematy (karty, kredyty) załatwiają grupy i filtry. Klasa mówi, jak szukać: konkretnej liczby w tabeli, instrukcji krok po kroku czy porównania dwóch rzeczy.

**Technika:** Proponowane klasy i ścieżki: `lookup` (BM25 ↑, tabele, kontekst top 3), `procedural` (kNN ↑, sąsiednie chunki sekcji), `comparison` (podzapytania per encja), `overview` (metadane i nagłówki, odpowiedź jako lista), `clarify` (bez wyszukiwania, prośba o doprecyzowanie), `out_of_scope` (odmowa bez LLM). Kolejność włączania: `out_of_scope`/`clarify` → `lookup` → `comparison` → `procedural` → `overview`.

1. **6 klas z propozycji, włączane po kolei (rekomendowane)** — każda z inną ścieżką; włączamy tylko te, które w benchmarku dają zysk.
2. **3 klasy: wyszukaj, doprecyzuj, odmów** — tylko bramka przed wyszukiwaniem, jedna ścieżka wyszukiwania.
3. **4 klasy: lookup, procedural, comparison, poza zakresem** — bez `overview` i `clarify` na start.

**Odpowiedź:** własna: coś takiego ale jeszcze weź pod uwagę że zawsze robimy bm25+ knn, 3 klasy: wyszukaj, doprecyzuj, odmów tylko bramka przed wyszukiwaniem, jedna ścieżka wyszukiwania. (2026-11-28)

## Q-19 · Reranker: który wariant domyślny do czasu benchmarku?
- Zakres: MVP
- Obszar: Wyszukiwanie
- Status: Rozstrzygnięte

**Biznes:** Rerank daje największy skok trafności, ale jest najdroższym i najwolniejszym etapem. Wszystko idzie przez API, bez lokalnych modeli (D-25, D-37).

**Technika:** Dostępne przez OpenRouter: (a) natywny `POST /api/v1/rerank` (np. `cohere/rerank-v3.5`), czyli klasyczny reranker; (b) Jev Decisions API, czyli `noul` per kandydat w jednym zapytaniu, sortowanie po P(tak), bardzo tanie, ale bez opublikowanych danych o polskim i latencji; (c) LLM listwise (Gemini Flash), najdroższe i najwolniejsze. Benchmark i tak porówna wszystkie warianty.

1. **Cohere rerank przez OpenRouter domyślnie, Jev jako wariant (rekomendowane)** — sprawdzony typ rerankera; Jev mierzony obok na golden secie.
2. **Jev noul-rank domyślnie** — najtańszy i najbliżej idei Basal; ryzyko nieznanej jakości dla PL.
3. **Jev jako filtr 30 → 10, potem Cohere** — taniej niż sam Cohere na dużej liczbie kandydatów.

**Odpowiedź:** własna: Na start rerank = Jev noul na fragment przez OpenRouter (jedno pytanie na kandydata w jednym zapytaniu, sortowanie po P(tak)). Klasyczny reranker przez OpenRouter (np. cohere/rerank-v3.5) jeszcze rozważamy. Na natywny /rerank lub /rank w Jev nie czekamy — jeśli go nie ma, odpuszczamy ten wątek. (2026-11-28)

## Q-20 · Jak wydajemy nowe wersje promptów?
- Zakres: MVP
- Obszar: Generowanie
- Status: Rozstrzygnięte

**Biznes:** Zmiana promptu działa od razu po zapisie, więc bez procesu łatwo o regresję, której nikt nie zauważy.

**Technika:** Langfuse ma wersje i etykiety. Ragger pobiera prompt po etykiecie z cache'em i fallbackiem z repo. Promptfoo i `ragger bench` przyjmują etykietę jako parametr.

1. **`staging` → testy → `production` (rekomendowane)** — przeniesienie etykiety `production` dopiero po werdykcie „poprawa” albo „bez zmian”.
2. **Edycja `production` wprost** — najszybciej, testy po fakcie.
3. **Prompty tylko w repo** — Langfuse tylko podgląda; zmiana promptu = commit i PR.

**Odpowiedź:** opcja 1: `staging` → testy → `production` (2026-11-28)

## Q-21 · Co znaczy „usunięcie dokumentu z katalogu”?
- Zakres: MVP
- Obszar: Dokumenty
- Status: Rozstrzygnięte

**Biznes:** Użytkownik musi mieć pewność, że usunięty dokument przestaje pojawiać się w odpowiedziach. Pomyłkowe usunięcie nie powinno jednak oznaczać ponownego wgrywania i indeksowania.

**Technika:** Dziś katalog to lista dokumentów w Raggerze (D-54), a usunięcie kasuje plik, metadane i chunki (D-55). Kosz to flaga `deleted_at` i filtr w Qdrant oraz sprzątanie po N dniach. Synchronizacja z folderem na dysku to osobny mechanizm (obserwator folderu, mapowanie ścieżka → `doc_id`, wykrywanie zmian i usunięć).

1. **Katalog w Raggerze, twarde usunięcie z potwierdzeniem (rekomendowane)** — najprościej; dokument znika od razu ze wszystkiego.
2. **Katalog w Raggerze + kosz na 30 dni** — dokument od razu niewidoczny w wyszukiwaniu, do przywrócenia bez ponownego ingestu.
3. **Synchronizacja z folderem na dysku** — Ragger obserwuje wskazany folder: nowy plik → ingest, zmieniony → nowa wersja, usunięty → usunięcie z indeksu.

**Odpowiedź:** opcja 2: Katalog w Raggerze + kosz na 30 dni — Katalog = lista własnych dokumentów i dokumentów grup; usunięcie z potwierdzeniem; kosz na 30 dni. (2026-11-28)

## Q-22 · Router: jak łączę Twoje odpowiedzi na Q-17 i Q-18?
- Zakres: MVP
- Obszar: Router
- Status: Rozstrzygnięte

**Biznes:** W Q-17 wskazałeś klasy: rozbicie pytania z wieloma intencjami (decomposition), zwykłe wyszukiwanie (retrieve) i zwykłą rozmowę (odpowiedź urwała się na „jak emo…”, bo pole miało limit 500 znaków, już podniesiony). W Q-18: zawsze BM25 + kNN, a klasy „wyszukaj, doprecyzuj, odmów” jako bramka przed jedną ścieżką wyszukiwania. Chcę mieć pewność, że łączę to dobrze.

**Technika:** Wszystkie klasy, które szukają, używają tej samej ścieżki: BM25 ‖ kNN → RRF → Drex Max → Cohere. Decomposition puszcza ją raz na każde podpytanie. Klasyfikacja: jedno wywołanie Drex Max `choice`.

1. **5 klas: retrieve, decompose, clarify, chitchat, refuse (rekomendowane)** — retrieve: jedna ścieżka; decompose: rozbicie na podpytania i ta sama ścieżka dla każdego; clarify: prośba o doprecyzowanie; chitchat: krótka rozmowa bez wyszukiwania; refuse: poza zakresem (np. pogoda), grzeczna odmowa.
2. **3 klasy: retrieve, decompose, chitchat** — doprecyzowanie i odmowa robi LLM w odpowiedzi, bez osobnej klasy.
3. **4 klasy: retrieve, decompose, clarify, refuse** — zwykła rozmowa traktowana jak refuse.

**Odpowiedź:** opcja 1: 5 klas: retrieve, decompose, clarify, chitchat, refuse (2026-11-28)

## Q-23 · Router w MVP czy w P1?
- Zakres: MVP
- Obszar: Router
- Status: Rozstrzygnięte

**Biznes:** Według Q-01 warstwa agentowa miała trafić do P1, ale piszesz, że router ma „aktualnie” 3 klasy. Decomposition to element agentic RAG i wydłuża MVP.

**Technika:** Bramka (retrieve / clarify / refuse / chitchat) to jedno wywołanie Drex Max i proste gałęzie. Decomposition wymaga rozbicia przez LLM, kilku przebiegów pipeline'u i złożenia odpowiedzi.

1. **Bramka w MVP, decomposition w P1 (rekomendowane)** — szybko widać korzyść (brak zbędnych wyszukiwań); rozbijanie pytań, gdy podstawowy pipeline jest zmierzony.
2. **Cały router z decomposition w MVP** — pełny flow od początku, dłużej do pierwszego działania.
3. **Router w całości w P1** — MVP zawsze szuka.

**Odpowiedź:** opcja 1: Bramka w MVP, decomposition w P1 (2026-11-28)

## Q-24 · Decomposition: jak składamy odpowiedź z kilku podpytań?
- Zakres: P1
- Obszar: Router
- Status: Rozstrzygnięte

**Biznes:** Przykład z Q-17: „Podaj liczbę kont w banku i jaka jest jutro pogoda”. Jedna część jest w dokumentach, druga nie. Użytkownik powinien dostać odpowiedź na to, co się da, i jasną informację, czego nie ma.

**Technika:** LLM rozbija pytanie na maks. N podpytań, a każde przechodzi pełny pipeline. Potem albo jedna odpowiedź z sekcjami, albo wspólna pula kandydatów i jedna synteza. Każde podpytanie może dostać inną klasę (np. retrieve + refuse).

1. **Każde podpytanie osobno, odpowiedź w sekcjach, maks. 3 podpytania (rekomendowane)** — czytelne i łatwe do zmierzenia per podpytanie; „nie wiem” lub odmowa tylko dla danej części.
2. **Wspólna pula kandydatów i jedna synteza** — krótsza odpowiedź, trudniej ocenić, która część zawiodła.
3. **Tylko rozbicie i doprecyzowanie** — bot pyta, od której części zacząć.

**Odpowiedź:** opcja 1: Każde podpytanie osobno, odpowiedź w sekcjach, maks. 3 podpytania (2026-11-28)

## Q-25 · Kiedy Ragger mówi „nie wiem”?
- Zakres: MVP
- Obszar: Generowanie
- Status: Rozstrzygnięte

**Biznes:** Lepsze uczciwe „nie wiem” niż zmyślona opłata. Zbyt częste „nie wiem” zniechęca jednak do korzystania.

**Technika:** Sygnały: Drex Max nie przepuścił żadnego kandydata powyżej progu, najwyższy score Cohere jest niski, a LLM ma instrukcję odpowiadać tylko z kontekstu. Bramka przed LLM oszczędza koszt i chroni przed halucynacją.

1. **Bramka + LLM: brak kandydatów po Drex Max lub niski score Cohere → „nie wiem” bez wywołania LLM; inaczej LLM może jeszcze odmówić (rekomendowane)** — progi strojone na case'ach `must_abstain`.
2. **Zawsze decyduje LLM** — prościej; wywołujemy LLM nawet przy pustym kontekście.
3. **Tylko bramka** — LLM zawsze odpowiada, gdy ma kontekst.

**Odpowiedź:** opcja 1: Bramka + LLM: brak kandydatów po Drex Max lub niski score Cohere → „nie wiem” bez wywołania LLM; inaczej LLM może jeszcze odmówić (2026-11-28)

## Q-26 · Pytania z kontekstem rozmowy („a w banku B?”)
- Zakres: MVP
- Obszar: API
- Status: Rozstrzygnięte

**Biznes:** W playgroundzie i w SimplyBot pytania często nawiązują do poprzednich. Bez kontekstu „a w banku B?” nie da się wyszukać.

**Technika:** Ragger może być bezstanowy (klient przesyła historię, a Ragger przepisuje pytanie na samodzielne przed wyszukiwaniem) albo trzymać sesje. Przepisanie to jedno szybkie wywołanie LLM i dokłada latencję tylko przy obecnej historii.

1. **Bezstanowy: pole `history` w `/search` i `/answer`, przepisanie pytania gdy historia jest (rekomendowane)** — SimplyBot i UI same trzymają rozmowę.
2. **Sesje w Raggerze (`conversation_id`)** — wygodniej dla UI, Ragger przechowuje rozmowy.
3. **Bez kontekstu** — każde pytanie musi być samodzielne.

**Odpowiedź:** własna: SimplyBot korzysta z Raggera jako z wyszukiwarki, Sam w sobie Ragger jest aplikacją RAG z llm czyli chat botem. Do omówienia frontend ale tak musi być historia rozmowy, musi być na pewno możliwość wypowiedzenia zapytania i konwersacji przez ui Raggera (2026-11-28)

## Q-27 · Potwierdzenie zastosowania Langfuse (D-52)
- Zakres: MVP
- Obszar: Jakość
- Status: Rozstrzygnięte

**Biznes:** D-52 ma status „do potwierdzenia”, a tablica nie pozwala potwierdzać decyzji, tylko odpowiadać na pytania.

**Technika:** Tracing (span na etap), scores (flagi `hit_*`, metryki, 👍/👎, sędziowie online), datasets (golden z repo), experiments (przebieg = konfiguracja), prompt management (etykiety), LLM-as-judge na ~10% zapytań, annotation queues, dashboardy.

1. **Całość jak w D-52 (rekomendowane)**
2. **Bez sędziego online** — oceny LLM tylko w benchmarku, bez kosztu na prawdziwych zapytaniach.
3. **Tylko tracing, prompty i eksperymenty** — bez kolejek adnotacji i dashboardów na start.

**Odpowiedź:** własna: Wszystko co możemy to logujemy i sprawdzamy możliwości Langfuse'a (2026-11-28)

## Q-28 · Jak ustalamy próg Drex Max?
- Zakres: MVP
- Obszar: Wyszukiwanie
- Status: Rozstrzygnięte

**Biznes:** Za wysoki próg wycina dobre dokumenty, a wtedy Cohere ich nie zobaczy. Za niski nic nie filtruje i nie oszczędza.

**Technika:** Na golden secie znamy dla każdego case'u P(tak) oczekiwanego fragmentu. Można wybrać najwyższy próg, który zachowuje np. ≥95% dowodów, i co jakiś czas go przeliczać.

1. **Automatycznie z golden setu: najwyższy próg zachowujący ≥95% dowodów (rekomendowane)** — liczony w `ragger bench`, zapisany w konfiguracji i widoczny w werdykcie.
2. **Stałe 0,5** — prosto, bez kalibracji.
3. **Bez progu, stała liczba** — zawsze top 10 wg P(tak) do Cohere.

**Odpowiedź:** własna: Próg 0,75 z jeva (2026-11-28)

## Q-29 · Domyślny rozmiar chunka
- Zakres: MVP
- Obszar: Ingest
- Status: Rozstrzygnięte

**Biznes:** Za małe chunki gubią kontekst, np. nagłówek tabeli. Za duże rozmywają trafność i zwiększają koszt Cohere i LLM.

**Technika:** Chunking strukturalny (D-06) tnie po sekcjach, ale potrzebuje limitu. Tabele: wiersz lub grupa wierszy zawsze z nagłówkami kolumn. Benchmark i tak porówna rozmiary.

1. **Sekcje do ~500 tokenów, overlap ~50, tabele grupami wierszy z nagłówkami (rekomendowane)**
2. **Mniejsze, ~250 tokenów** — precyzyjniej dla lookupów z tabel, więcej chunków.
3. **Większe, ~1000 tokenów** — więcej kontekstu, mniej trafień na konkretne liczby.

**Odpowiedź:** własna: Zarekomenduj najlepszą liczbę - w tym procesie moglibyśmy wykorzystać llm do indeksacji. dODATKOwo jakie są najlepsze praktyki? (2026-11-28)

## Q-30 · Styl odpowiedzi: UI vs SimplyBot (głos)
- Zakres: MVP
- Obszar: Generowanie
- Status: Rozstrzygnięte

**Biznes:** W playgroundzie chcesz pełnej odpowiedzi z cytatami. Bot głosowy potrzebuje 1–2 krótkich zdań bez markdown i z kwotami do odczytu.

**Technika:** Ten sam pipeline, różny prompt odpowiedzi. Parametr `style` wybiera prompt w Langfuse (`answer_text` / `answer_voice`). Alternatywnie SimplyBot sam skraca odpowiedź, ale to drugie wywołanie LLM.

1. **Parametr `style`: `text` (domyślny) i `voice` (rekomendowane)** — jeden LLM, dwa prompty, cytaty zawsze w osobnym polu `sources`.
2. **Ragger zawsze `text`, SimplyBot skraca sam** — prostszy Ragger, dodatkowa latencja w rozmowie.
3. **SimplyBot używa `/search` i generuje odpowiedź sam** — Ragger nie odpowiada botowi.

**Odpowiedź:** własna: SimplyBot zawsze /search, endpoint /answer zwraca odpowiedz na podstawie promptu Raggera. SimpltyBot w ustawieniach powinien mieć głos jaki wybieramy z elhvenlabsa oraz tempo odpowiedzi oraz jak chcemy generować odpowiedz i swój własny prompt (2026-11-28)

## Q-31 · Zakres wyszukiwania: w czym szukamy domyślnie?
- Zakres: MVP
- Obszar: Uprawnienia
- Status: Rozstrzygnięte

**Biznes:** Użytkownik ma swój katalog i kilka grup. W playgroundzie możesz chcieć zawęzić pytanie do jednego zestawu dokumentów, np. tylko TOiP.

**Technika:** Filtr ACL zawsze ogranicza do tego, co użytkownik może widzieć. Dodatkowo parametr `scope` (lista: `private`, ID grup, ID dokumentów) zawęża wyszukiwanie. SimplyBot zawsze podaje grupy (D-29).

1. **Domyślnie wszystko, do czego mam dostęp, z opcjonalnym zawężeniem `scope` (rekomendowane)** — w UI wybór katalogów i grup obok pola pytania.
2. **Domyślnie tylko mój katalog** — grupy trzeba wybrać jawnie.
3. **Zawsze trzeba wybrać zakres** — bez domyślnego.

**Odpowiedź:** opcja 1: Domyślnie wszystko, do czego mam dostęp, z opcjonalnym zawężeniem `scope` (2026-11-28)

## Q-32 · Chunking: rozmiar i LLM przy indeksowaniu (rekomendacja)
- Zakres: MVP
- Obszar: Ingest
- Status: Rozstrzygnięte

**Biznes:** Poprosiłeś o rekomendację i dobre praktyki (Q-29). Chunk to jednostka, którą znajduje wyszukiwarka i którą widzi LLM. Za mały gubi kontekst (np. nagłówek tabeli), za duży rozmywa trafność i podnosi koszt Cohere i LLM.

**Technika:** Dobre praktyki: (1) **cięcie po strukturze** dokumentu (sekcje, nagłówki z Docling), nie po liczbie znaków; (2) **ścieżka nagłówków doklejona do chunka** („Taryfa › Karty › Wypłaty”); (3) **tabele nigdy nie są rozcinane w połowie wiersza**, duże tabele idą grupami wierszy z powtórzonym nagłówkiem kolumn; (4) **small-to-big**: szukamy po małych chunkach (~300–400 tokenów), a LLM dostaje całą sekcję-rodzica (do ~1500 tokenów) dla top-5; (5) overlap ~10–15% tylko dla prozy; (6) **LLM przy indeksowaniu**: tzw. contextual retrieval, czyli LLM (Gemini Flash) pisze 1–2 zdania kontekstu dla każdego chunka na podstawie całego dokumentu, a ten kontekst dokleja się przed embeddingiem i BM25. Anthropic raportował, że wyraźnie zmniejsza to liczbę pominiętych fragmentów. Koszt rośnie z liczbą chunków, ale cache promptu z dokumentem go obniża. Dalej: LLM wyciąga metadane (produkt, data obowiązywania) i przykładowe pytania do chunka.

1. **MVP: struktura + nagłówki + small-to-big (~350 / sekcja ≤1500), tabele wierszami; contextual retrieval LLM jako pierwszy wariant w benchmarku (rekomendowane)** — deterministyczny start, LLM włączamy, gdy pokaże zysk.
2. **Od razu z LLM (contextual retrieval) w MVP** — prawdopodobnie lepsza trafność od początku, wolniejszy i droższy ingest.
3. **Prosto: stałe ~500 tokenów po sekcjach, bez small-to-big** — mniej logiki, gorzej dla długich sekcji.

**Odpowiedź:** własna: MVP: struktura + nagłówki + small-to-big (~350 / sekcja ≤1500), tabele wierszami; contextual retrieval LLM jako pierwszy wariant w benchmarku chce mieć opcje wyboru sposobu chunkwowania dla dokumentu i np możliwość porównania ich. doDATKOWO powinniśmy się zastanowić nad wrzucaniem całego dokumentu lub chunka przed i Chinka po do kontekstu llma, czasami jeden chunk nie oddaje wszystkich informacji (2026-11-28)

## Q-33 · Czat Raggera: czy zapisujemy rozmowy?
- Zakres: MVP
- Obszar: UI
- Status: Rozstrzygnięte

**Biznes:** Ragger ma być chatbotem z historią (D-75). Chodzi o to, czy po odświeżeniu strony rozmowy są dalej dostępne i czy można do nich wrócić, jak w ChatGPT.

**Technika:** Rozmowy w SQLite (tytuł, tury, `trace_id` każdej odpowiedzi, zakres wyszukiwania) z listą po lewej stronie. Alternatywnie tylko w pamięci przeglądarki. Trace'y i tak są w Langfuse.

1. **Zapisane rozmowy per użytkownik, lista po lewej, usuwanie rozmowy (rekomendowane)**
2. **Tylko bieżąca sesja w przeglądarce** — prościej, historia ginie po zamknięciu.
3. **Zapisane, ale admin widzi rozmowy wszystkich** — wgląd w użycie, mniej prywatności.

**Odpowiedź:** własna: tak user, ma mieć historię konwersacji tak jak jest w chatgpt (2026-11-28)

## Q-34 · Co, gdy przez próg 0,75 przejdzie mało fragmentów?
- Zakres: MVP
- Obszar: Wyszukiwanie
- Status: Rozstrzygnięte

**Biznes:** Próg 0,75 (D-77) jest wysoki. Czasem przejdzie 1–3 fragmentów, a czasem żaden, choć dobry fragment był na liście z niższym P(tak).

**Technika:** Zero ocalałych → „nie wiem” bez LLM (Q-25). Przy 1–4 Cohere ma mało materiału. Można dobrać kilka najlepszych poniżej progu albo przyjąć wynik. Benchmark pokaże, ile dowodów odpada przy 0,75.

1. **0 → „nie wiem”; 1–4 → Cohere tylko na nich (rekomendowane)** — próg traktujemy dosłownie, a benchmark zmierzy koszt.
2. **Zawsze minimum 3: dobieramy najlepszych poniżej progu** — mniej „nie wiem”, ryzyko słabszego kontekstu.
3. **Zero → druga próba z progiem 0,5** — więcej trafień kosztem dodatkowego czasu.

**Odpowiedź:** opcja 1: 0 → „nie wiem”; 1–4 → Cohere tylko na nich (2026-11-28)

## Q-35 · „Wypowiedzenie zapytania” w UI Raggera — głos czy tekst?
- Zakres: MVP
- Obszar: UI
- Status: Rozstrzygnięte

**Biznes:** W Q-26 napisałeś o „możliwości wypowiedzenia zapytania i konwersacji przez UI Raggera”. Nie wiem, czy chodzi o mówienie do mikrofonu, czy o zadawanie pytań w czacie.

**Technika:** Dyktowanie: przycisk mikrofonu, STT (ElevenLabs jak w SimplyBot albo wbudowane w przeglądarkę), tekst trafia do pola pytania. Pełna rozmowa głosowa to już zakres SimplyBota.

1. **Czat tekstowy + przycisk dyktowania przez ElevenLabs STT (rekomendowane)**
2. **Tylko czat tekstowy** — głos zostaje w SimplyBot.
3. **Pełna rozmowa głosowa także w Raggerze** — dubluje SimplyBota.

**Odpowiedź:** opcja 3: Pełna rozmowa głosowa także w Raggerze (2026-11-28)

## Q-36 · Klasa `chitchat`: jak odpowiadamy?
- Zakres: MVP
- Obszar: Router
- Status: Rozstrzygnięte

**Biznes:** Na „cześć” albo „dzięki” Ragger powinien odpowiedzieć naturalnie, ale nie udawać, że zna odpowiedzi spoza dokumentów.

**Technika:** Krótki prompt `chitchat` w Langfuse (bez kontekstu), odpowiedź 1–2 zdania z delikatnym kierowaniem na dokumenty („w czym mogę pomóc w Twoich dokumentach?”). Alternatywnie stałe szablony.

1. **Krótki LLM z promptem `chitchat`, bez wyszukiwania (rekomendowane)**
2. **Stałe szablony** — zero kosztu, mniej naturalnie.
3. **Traktuj jak `refuse`** — każda luźna rozmowa to grzeczna odmowa.

**Odpowiedź:** opcja 3: Traktuj jak `refuse` (2026-11-28)

## Q-37 · Klasa `clarify`: kto formułuje pytanie doprecyzowujące?
- Zakres: MVP
- Obszar: Router
- Status: Rozstrzygnięte

**Biznes:** Dobre dopytanie oszczędza rundę („Chodzi o przelew krajowy czy zagraniczny?”). Ogólne „Doprecyzuj pytanie” irytuje.

**Technika:** LLM dostaje pytanie, historię i ewentualnie nazwy grup użytkownika, po czym formułuje jedno konkretne dopytanie, najlepiej z 2–3 propozycjami. Szablon jest tańszy, ale ogólny.

1. **LLM formułuje jedno dopytanie z 2–3 propozycjami (rekomendowane)**
2. **Szablon** — „Czy możesz doprecyzować, czego dotyczy pytanie?”
3. **Bez `clarify` — próbujemy wyszukać i ewentualnie mówimy „nie wiem”**

**Odpowiedź:** własna: LLM z grzecznym pytaniem w czym pomóc (2026-11-28)

## Q-38 · Langfuse loguje wszystko — także treść?
- Zakres: MVP
- Obszar: Jakość
- Status: Rozstrzygnięte

**Biznes:** Logujemy wszystko (D-76), a Langfuse jest w chmurze (D-35). Pytania użytkowników i fragmenty dokumentów trafiają więc do dostawcy. Przy publicznych i fikcyjnych dokumentach to akceptowalne, ale warto to świadomie potwierdzić.

**Technika:** Pełna treść daje najlepszą diagnostykę (widać, który fragment był na której pozycji). Alternatywa: maskowanie wzorców PII (PESEL, IBAN, e-mail, telefon) przed wysłaniem albo tylko ID fragmentów zamiast tekstu.

1. **Pełna treść, z maskowaniem wzorców PII w pytaniach (rekomendowane)**
2. **Pełna treść bez maskowania** — lokalna pokazówka, fikcyjne dane.
3. **Tylko ID fragmentów i metryki** — bez tekstu w Langfuse, słabsza diagnostyka.

**Odpowiedź:** opcja 2: Pełna treść bez maskowania (2026-11-28)

## Q-39 · Na jakich dokumentach budujemy pierwszy golden set?
- Zakres: MVP
- Obszar: Jakość
- Status: Rozstrzygnięte

**Biznes:** Golden set potrzebuje konkretnych dokumentów, a korpusu nie ustalaliśmy z góry (Q-02). Bez pierwszego zestawu nie zmierzymy niczego.

**Technika:** Rag_benchmark ma scraper publicznych TOiP 10 banków (linki do sprawdzenia). Ich gęste tabele to dobry test chunkingu i BM25. Do tego mogą dojść Twoje PDF-y.

1. **TOiP 3–5 banków ze scrapera Rag_benchmark jako grupa „banki-toip” (rekomendowane)**
2. **Twoje własne PDF-y** — podasz, jakie.
3. **Mieszanka: TOiP + 2–3 Twoje dokumenty innego typu (np. regulamin, instrukcja)**

**Odpowiedź:** własna: część pobranych dokumentów które będą zebrane (2026-11-28)

## Q-40 · Ile historii rozmowy bierzemy do przepisania pytania?
- Zakres: MVP
- Obszar: API
- Status: Rozstrzygnięte

**Biznes:** Za mało historii i „a w banku B?” nie zadziała. Za dużo i stare wątki mieszają się z nowym pytaniem.

**Technika:** Przepisanie (LLM) dostaje ostatnie N tur i zwraca samodzielne pytanie, które trafia do BM25 i kNN oraz jest widoczne w lejku etapów. Bez historii przepisanie jest pomijane.

1. **Ostatnie 6 tur (3 pytania + 3 odpowiedzi), odpowiedzi skrócone (rekomendowane)**
2. **Ostatnie 2 tury** — taniej, krótsze nawiązania.
3. **Cała rozmowa** — pełny kontekst, rosnący koszt.

**Odpowiedź:** własna: ostatnie 5 tur (2026-11-28)

## Q-41 · Limity uploadu
- Zakres: MVP
- Obszar: Ingest
- Status: Rozstrzygnięte

**Biznes:** Lokalna pokazówka, ale bez limitów jeden duży plik może zablokować kolejkę ingestu na długo.

**Technika:** Docling na CPU przetwarza duży PDF w minutach. Kolejka działa w procesie (D-23), więc wiele dużych plików ustawia się w kolejce. Limity sprawdzane przed przyjęciem pliku.

1. **Do 50 MB i 300 stron na plik, do 20 plików w paczce, 2 ingesty naraz (rekomendowane)**
2. **Bez limitów** — lokalnie i tak tylko Ty.
3. **Ostrożnie: 20 MB, 100 stron, 5 plików, 1 ingest naraz**

**Odpowiedź:** opcja 2: Bez limitów (2026-11-28)

## Q-42 · Jak przechowujemy kilka strategii chunkowania dokumentu?
- Zakres: MVP
- Obszar: Ingest
- Status: Rozstrzygnięte

**Biznes:** Chcesz wybierać strategię chunkowania dla dokumentu i porównywać strategie (D-88). Trzeba ustalić, czy dokument ma naraz kilka wersji chunków, czy tylko jedną aktywną.

**Technika:** (a) Każdy profil to osobna kolekcja w Qdrant, dokument może mieć kilka wariantów, ale wyszukiwanie używa jednego aktywnego profilu. Porównanie jest wtedy natychmiastowe, kosztem większego indeksu. (b) Jeden aktywny wariant, a porównanie robi chunking „na próbę” bez zapisu do wyszukiwania, tylko do podglądu i benchmarku.

1. **Aktywny profil w wyszukiwaniu + warianty do porównania w osobnych kolekcjach, tworzone na żądanie (rekomendowane)** — porównanie i benchmark na prawdziwym indeksie, wyszukiwanie niezmienione.
2. **Tylko jeden wariant; porównanie jako podgląd na próbę bez indeksowania** — mniejszy indeks, brak benchmarku wariantów.
3. **Wszystkie profile zawsze zindeksowane** — zmiana profilu bez ponownego ingestu, kilkukrotnie większy indeks i koszt embeddingów.

**Odpowiedź:** opcja 1: Aktywny profil w wyszukiwaniu + warianty do porównania w osobnych kolekcjach, tworzone na żądanie — w ui chunkowania widzę strategie i na bazie tego mogę wybrać która będzie główną lub na którą zmienimy. Aktualnie wybieramy jeden profil i tak działamy (2026-11-28)

## Q-43 · Jaki kontekst trafia do LLM: chunk, sąsiedzi, sekcja czy cały dokument?
- Zakres: MVP
- Obszar: Generowanie
- Status: Rozstrzygnięte

**Biznes:** Słusznie zauważyłeś, że jeden chunk często nie oddaje całości: tabela bez wiersza nagłówka, instrukcja bez poprzedniego kroku.

**Technika:** Opcje rozszerzania dla każdego z top 5: ±1 sąsiedni chunk, cała sekcja-rodzic (small-to-big, do ~1500 tokenów) albo cały dokument, gdy jest krótszy niż próg (np. 4000 tokenów). Nakładające się fragmenty łączymy. Więcej kontekstu oznacza wyższy koszt LLM i ryzyko „rozmycia”, więc benchmark porówna warianty (`hit_context`, faithfulness).

1. **Domyślnie sekcja-rodzic; cały dokument, gdy krótki (<4000 tokenów); ±1 sąsiad jako wariant (rekomendowane)**
2. **Domyślnie chunk ±1 sąsiad** — mniej tokenów, dobre dla tabel i krótkich instrukcji.
3. **Do wyboru w zapytaniu / profilu dokumentu** — bez stałego domyślnego.

**Odpowiedź:** własna: na razie bez sąsiadów, ale zrobimy benchmark z tym (2026-11-28)

## Q-44 · Głos w Raggerze: wspólny moduł z SimplyBotem?
- Zakres: P1
- Obszar: Głos
- Status: Rozstrzygnięte

**Biznes:** Rozmowa głosowa ma być i w Raggerze (D-90), i w SimplyBot. Dwa osobne wdrożenia to podwójna praca i dwa zestawy błędów.

**Technika:** Voice gateway (WebSocket audio, ElevenLabs STT/TTS, wykrywanie końca wypowiedzi, przerywanie) można wydzielić jako pakiet lub mały serwis używany przez oba UI. Wtedy różni się tylko „mózg”: w Raggerze `/answer`, w SimplyBot bot-core.

1. **Wspólny pakiet voice gateway, najpierw w SimplyBot (Track A), potem podpięty w Raggerze (rekomendowane)**
2. **Osobna implementacja w Raggerze** — niezależność projektów, dubel pracy.
3. **Ragger bez własnego głosu: przycisk „rozmawiaj” otwiera SimplyBota z grupą Raggera**

**Odpowiedź:** opcja 2: Osobna implementacja w Raggerze (2026-11-28)

## Q-45 · Jakie dokumenty zbierasz do pierwszego golden setu?
- Zakres: MVP
- Obszar: Jakość
- Status: Rozstrzygnięte

**Biznes:** Golden set czeka na Twoje dokumenty (D-94, QA-20 zablokowane). Żeby przygotować generator przypadków, dobrze wiedzieć, jakiego typu będą dokumenty.

**Technika:** Generator pytań i dopasowanie dowodu działają inaczej dla tabel (opłaty, limity) i dla prozy (regulaminy, instrukcje). Najlepiej mieć oba typy. Na start wystarczy 10–20 dokumentów.

1. **Mieszanka: tabele opłat (np. TOiP) + regulaminy/instrukcje, 10–20 PDF (rekomendowane)**
2. **Tylko tabele opłat (TOiP)** — najprostsze pytania z jednoznacznymi odpowiedziami.
3. **Tylko proza (regulaminy, FAQ)**

**Odpowiedź:** własna: jeszcze nie wiem (2026-11-28)

**Aktualizacja (2026-11-29):** mieszanka tabel i prozy; **golden v1 = tylko PKO BP** (`dane/PKOBP/`, 119 PDF). Pytania porównawcze między bankami wracają, gdy dojdzie drugi bank (np. `dane/VeloBank/`, QA-21) — D-98.

## Q-46 · Bez limitów uploadu: jak pracuje kolejka?
- Zakres: MVP
- Obszar: Ingest
- Status: Rozstrzygnięte

**Biznes:** Bez limitów (Q-41) jeden ogromny PDF może na długo zablokować indeksowanie kolejnych plików.

**Technika:** Kolejka w procesie (D-23). Opcje: przetwarzanie po kolei, 2 równoległe joby albo duże pliki w osobnej kolejce. Do tego anulowanie joba i ostrzeżenie przy bardzo dużym pliku.

1. **Po kolei, z anulowaniem i ostrzeżeniem przy dużych plikach (rekomendowane)** — przewidywalne na laptopie.
2. **2 joby równolegle** — szybciej przy wielu małych plikach, większe obciążenie.
3. **Osobna kolejka dla dużych plików** — małe pliki nie czekają na duże.

**Odpowiedź:** opcja 2: 2 joby równolegle (2026-11-28)

## Q-47 · Budżet latencji `/v1/search` dla SimplyBota
- Zakres: MVP
- Obszar: API
- Status: Rozstrzygnięte

**Biznes:** SimplyBot to rozmowa głosowa: cisza dłuższa niż ok. 1,5 s brzmi jak zawieszenie. Budżet mówi, kiedy Ragger rezygnuje z wolniejszego etapu (Drex Max, Cohere), żeby zdążyć — kosztem nieco gorszej kolejności fragmentów.

**Technika:** ADR 0001 (`docs/adr/0001-stack-and-service-boundaries.md`) proponuje budżety per etap i fallbacki; każdy fallback trafia do pola `degraded` i trace'u. Benchmark (QA-16) pokaże, ile jakości kosztuje pominięcie etapu.

1. **p95 ≤ 1,2 s, p50 ≤ 0,8 s (rekomendowane)** — Drex Max 500 ms, Cohere 300 ms, po przekroczeniu fallback; mieści się w naturalnej pauzie rozmowy.
2. **p95 ≤ 2 s** — więcej czasu na Drex Max i Cohere, mniej fallbacków; SimplyBot musi grać „chwileczkę” przy dłuższych zapytaniach.
3. **Bez twardego budżetu w MVP** — mierzymy latencję w Langfuse i ustalamy budżet po pierwszym benchmarku.

**Odpowiedź:** opcja 2: p95 ≤ 2 s (2026-11-29)

## Q-48 · Budżet na płatne generowanie kandydatów golden setu
- Zakres: MVP
- Obszar: Jakość
- Status: Rozstrzygnięte

**Biznes:** Bez kandydatów nie ma golden v1, a bez golden setu R0 nie zmierzy, czy wyszukiwanie trafia. Generowanie to jedyny płatny krok przed R0: model pisze ~150 pytań na podstawie stron PDF PKO, potem Ty je przeglądasz.

**Technika:** `ragger-bench generate --dry-run` (cennik `google/gemini-3.8-flash` z 2026-11-29: $0.825 / 1M tok. wejścia, $4.125 / 1M wyjścia): ~76 wywołań × ~1,7 tys. tokenów wejścia ≈ **$0.42**; limit 80 wywołań ≈ **$0.44**. Szacunek orientacyjny (~3,5 znaku/token, 250 tok./kandydata); tokeny rozumowania mogą podnieść koszt 2–3×. Generator przerywa przy 401/402/429 i zapisuje wynik po każdym wywołaniu.

1. **Zgoda do $1 (rekomendowane)** — pokrywa szacunek z zapasem na tokeny rozumowania; jeden przebieg z limitem 80 wywołań.
2. **Zgoda do $0.50** — dokładnie szacunek; jeśli model zużyje więcej tokenów, przebieg skończy się na mniejszej liczbie kandydatów.
3. **Wstrzymaj** — golden set ręcznie albo później; R0 bez pomiaru hit@k.

**Odpowiedź:** własna: zgoda na płatny `generate` przy koszcie < 1 USD (łączny budżet 0,99 USD liczony z `usage.cost` OpenRoutera, księga `bench/golden/spend.yaml`). Bez czekania na przegląd: pierwszych 100 poprawnych kandydatów (walidacja cytatu + dedup) → `golden-v1.yaml` jako ROBOCZY (`status: draft`, `review_status: pending`); właściciel przejrzy je w `ragger-bench review`. Wynik: 150 kandydatów w 48 wywołaniach, koszt 0,3727 USD (2026-11-29) — D-118

## Q-49 · Akceptacja ADR 0001 i kontraktu `/v1/search`
- Zakres: MVP
- Obszar: Architektura
- Status: Otwarte

**Biznes:** ADR spisuje, co jest w Raggerze, a co poza nim (SimplyBot woła tylko `/v1/search`), jaki jest stack i budżet czasu (p95 ≤ 2 s, D-111). Po akceptacji SimplyBot może budować integrację na makiecie kontraktu, zanim pipeline będzie gotowy.

**Technika:** `docs/adr/0001-stack-and-service-boundaries.md` + `docs/api/search.openapi.yaml`. Skeleton codexa jest z nim zgodny; rozbieżności (np. `/health` bez `/v1`, brak wolumenu danych) są w `.agent/context/changes/sh-04-adr/research.md` i zamienione na zadania SH-11, SH-12 albo zamknięte.

1. **Akceptuję ADR i kontrakt jako `v1` (rekomendowane)** — SH-04 Done; zmiany kontraktu tylko kompatybilne wstecz albo `/v2`.
2. **Akceptuję ADR, kontrakt jeszcze otwarty** — kontrakt stabilizujemy w R3 razem z SimplyBotem.
3. **Do poprawy** — wpisz, co zmienić.

**Odpowiedź:**

## Q-50 · Oceny ryzyk w strategii testów
- Zakres: MVP
- Obszar: Jakość
- Status: Otwarte

**Biznes:** Oceny wpływu i prawdopodobieństwa decydują, ile testów piszemy dla danego obszaru. Dopóki ich nie potwierdzisz, mapa jest szkicem i agent nie może na jej podstawie zmniejszać głębokości testów.

**Technika:** `docs/testing-strategy.md` §1: m.in. dostęp do cudzych dokumentów (wysoki/średnie), klucz API poza grupami (wysoki/średnie), injection z PDF (średni/średnie), wyciek klucza (wysoki/niskie), ryzyka golden setu G1–G7.

1. **Potwierdzam oceny bez zmian (rekomendowane)** — mapa przestaje być draftem, SH-10 Done.
2. **Potwierdzam z poprawkami** — wpisz, które oceny zmienić.
3. **Odłóż** — mapa zostaje draftem; głębokość testów bez obniżeń.

**Odpowiedź:**

## Q-51 · Nowe zależności frontendu
- Zakres: P1
- Obszar: Frontend
- Status: Otwarte

**Biznes:** Specyfikacja UX proponuje biblioteki dopiero przy realnej potrzebie. Każda to dodatkowy koszt utrzymania, więc chcę Twojej zgody z góry albo zasady „pytaj przy pierwszym użyciu”.

**Technika:** `react-router` (R4/R5), `@tanstack/react-query`, `@tanstack/react-virtual` (UI-23), MSW, `jest-axe` (UI-24), Playwright (E2E od R2+). Dziś są tylko `react` i `react-dom`. AGENTS.md każe najpierw użyć tego, co już jest. Źródło: `docs/ux/frontend-spec.md` §7.

1. **Dodajemy przy pierwszej realnej potrzebie, z krótką notką w PR (rekomendowane)** — bez dodatkowych pytań do Ciebie.
2. **Zatwierdzam listę teraz** — agent dodaje je wg planu.
3. **Bez nowych zależności** — własne hooki, paginacja, ręczny mock; więcej kodu własnego.

**Odpowiedź:**

## Q-52 · Co widzi kto „pod spodem” i kto dostaje link do Langfuse
- Zakres: MVP
- Obszar: UX / Bezpieczeństwo
- Status: Otwarte

**Biznes:** Podgląd lejka, kosztów i trace’ów pomaga operatorowi, ale trace’y w Langfuse zawierają pełną treść pytań i fragmentów (D-76). Link do trace’u omija podział na grupy, jeśli ktoś ma konto Langfuse.

**Technika:** `docs/ux/frontend-spec.md` §4.3. Backend filtruje lejek po ACL niezależnie od wyboru. Pytanie dotyczy tylko tego, co pokazujemy członkowi: lejek własnych zapytań, koszty, czasy, prompty, link do trace’u.

1. **Admin widzi wszystko; członek lejek i czasy własnych zapytań, bez promptów, kosztów i linku do Langfuse (rekomendowane)**
2. **Członek widzi też koszty i link do trace’u własnych zapytań** — wygodniej, ale link prowadzi do pełnej treści.
3. **Tylko admin widzi cokolwiek poza odpowiedzią** — najprościej, ale członek nie zrozumie wyniku.

**Odpowiedź:**

## Q-53 · Czy admin czyta prywatne dokumenty innych i 404 vs 403
- Zakres: MVP
- Obszar: Bezpieczeństwo
- Status: Otwarte

**Biznes:** D-29 mówi „admin widzi wszystko”. Przy danych osobowych to ważne: czy admin otwiera treść cudzego prywatnego dokumentu, czy tylko widzi, że istnieje. Drugie pytanie: co użytkownik widzi, gdy próbuje otworzyć nieswój dokument.

**Technika:** Dziś OpenAPI zwraca 403 przy jawnym `scope` na obcą grupę. Dla dokumentu, chunka i joba bez dostępu rekomenduję 404, żeby nie ujawniać istnienia. `docs/ux/frontend-spec.md` §5.

1. **Admin widzi metadane i status, treść prywatnych dokumentów tylko jawnym działaniem zapisanym w logu; 404 dla nieswojego zasobu, 403 tylko dla jawnego `scope` (rekomendowane)**
2. **Admin czyta wszystko bez ograniczeń (jak w D-29); 404 dla nieswojego zasobu**
3. **403 wszędzie** — czytelniejsze komunikaty, ale ujawnia istnienie zasobów.

**Odpowiedź:**

## Q-54 · Parametry logowania i sesji
- Zakres: MVP
- Obszar: Bezpieczeństwo
- Status: Otwarte

**Biznes:** D-01 ustala tylko login, hasło i sesję w cookie. Brakuje parametrów, od których zależy bezpieczeństwo, gdy ktoś wystawi tunel albo pokazówkę poza localhost.

**Technika:** Rekomendacja z `docs/ux/frontend-spec.md` §5: cookie HttpOnly, SameSite Strict, `Secure` poza localhost; sesja idle 8 h, bezwzględnie 7 dni; po 5 błędnych próbach opóźnienie/lockout 15 min; hasło min. 12 znaków; hasło tymczasowe z wymuszoną zmianą; zmiana hasła unieważnia sesje.

1. **Przyjmuję rekomendację (rekomendowane)** — trafia do AUTH-02 i UI-01/UI-18.
2. **Przyjmuję z poprawkami** — wpisz wartości.
3. **Odłóż do R4** — decyzja przy implementacji AUTH-02.

**Odpowiedź:**

## Q-55 · RODO: retencja trace’ów i rozmów, eksport, usunięcie konta
- Zakres: P1
- Obszar: Prywatność
- Status: Otwarte

**Biznes:** Pytania, rozmowy i trace’y mogą zawierać dane osobowe. Trzeba ustalić, jak długo je trzymamy i co się dzieje po usunięciu konta (dokumenty, punkty w Qdrant, trace’y).

**Technika:** Dziś brak decyzji. Langfuse Cloud przechowuje pełną treść (D-35, D-76, Q-38). Podmioty przetwarzające: OpenRouter, Cohere, Langfuse. Lokalna pokazówka z danymi fikcyjnymi lub publicznymi (D-17) ogranicza ryzyko; przy wyjściu poza nią trzeba to domknąć.

1. **Na pokazówce bez zmian, zadanie „RODO” przed jakimkolwiek wdrożeniem poza localhost (rekomendowane)**
2. **Domykamy teraz** — retencja trace’ów, eksport i usunięcie konta w R4.
3. **Maskowanie treści w Langfuse od razu** — ucisza ryzyko, ale utrudnia diagnozę.

**Odpowiedź:**

## Q-56 · Koszt, P(tak) i zdarzenia SSE w kontrakcie
- Zakres: MVP
- Obszar: Kontrakty
- Status: Otwarte

**Biznes:** Podgląd „pod spodem” wymaga danych, których kontrakt jeszcze nie ma: koszt per etap, P(tak) Drex Max w `stages`, zdarzeń postępu ingestu i adresu Langfuse. Bez nich UI może pokazać tylko część lejka.

**Technika:** `docs/api/search.openapi.yaml` ma `timings_ms`, `degraded`, `stage`; brak `cost`, `p_yes` i zdarzeń `job.*` (`docs/ingest-api.md` opisuje tylko endpoint). Propozycja zdarzeń: `docs/ux/frontend-spec.md` §4.2. Rozszerzenia wsteczne zgodne (pola opcjonalne). Dotyczy SH-13 i UI-15.

1. **Dodajemy pola opcjonalne do OpenAPI i zdarzenia `job.*` w SH-13 (rekomendowane)**
2. **Tylko pola, które już są** — UI pokazuje czasy i pozycje, bez kosztu i P(tak) do R1.
3. **Osobny endpoint debug** — oddziela dane diagnostyczne, ale to drugi kontrakt.

**Odpowiedź:**

## Q-57 · Budżety wydajności i kryteria użyteczności UI
- Zakres: P1
- Obszar: UX
- Status: Otwarte

**Biznes:** Żeby ocenić, czy UI jest „użyteczny”, potrzebujemy mierzalnych celów, a nie opinii.

**Technika:** Propozycje z `docs/ux/frontend-spec.md` §7: od logowania do pierwszej odpowiedzi z cytatem ≤3 min przy 1 PDF; pierwszy widoczny etap ≤1 s; pierwszy postęp ingestu ≤1 s; wskazanie etapu, na którym odpadł dowód, ≤30 s; początkowy JS ≤150 kB gzip.

1. **Przyjmuję jako cele, sprawdzane ręcznie na demo (rekomendowane)**
2. **Przyjmuję i dodaję do CI** (UI-24) — raport bundla i smoke a11y.
3. **Zmieniam wartości** — wpisz.

**Odpowiedź:**

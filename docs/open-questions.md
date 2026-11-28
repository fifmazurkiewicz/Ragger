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
- Status: Otwarte

**Biznes:** Router ma kierować pytania na strategię wyszukiwania, która najlepiej do nich pasuje, bez dokładania odczuwalnego opóźnienia. Pomyłka routera daje słabszą odpowiedź, a nie błędną akcję, więc przy niepewności wystarczy bezpieczna ścieżka domyślna.

**Technika:** Drex Max już działa w pipeline (filtr kandydatów), a pojedyncze `choice` to ok. 0,25 s i ułamek centa. Klasyfikator na embeddingach wymaga zebranych przykładów. LLM daje +0,5–1 s. Szczegóły w `docs/quality-vision.md` §6.

1. **Reguły + Drex Max `choice`, przy niskiej pewności ścieżka domyślna (rekomendowane)** — reguły łapią oczywistości (puste, jedno słowo), resztę klasyfikuje Drex Max z opisem klas; najpierw tylko logowanie, ścieżki włączane po zysku w benchmarku.
2. **Sam LLM (Gemini Flash) ze structured output** — elastyczniej (może od razu przepisać zapytanie), wolniej i drożej.
3. **Bez routera w P1** — jedna ścieżka dla wszystkich; router dopiero, gdy benchmark pokaże klasy z wyraźnie słabszymi wynikami.

**Odpowiedź:** —

## Q-18 · Klasy zapytań w Raggerze
- Zakres: P1
- Obszar: Wyszukiwanie
- Status: Otwarte

**Biznes:** Klasa zapytania to **typ potrzeby informacyjnej**, a nie temat. Tematy (karty, kredyty) załatwiają grupy i filtry. Klasa mówi, jak szukać: konkretnej liczby w tabeli, instrukcji krok po kroku czy porównania dwóch rzeczy.

**Technika:** Proponowane klasy i ścieżki: `lookup` (BM25 ↑, tabele, kontekst top 3), `procedural` (kNN ↑, sąsiednie chunki sekcji), `comparison` (podzapytania per encja), `overview` (metadane i nagłówki, odpowiedź jako lista), `clarify` (bez wyszukiwania, prośba o doprecyzowanie), `out_of_scope` (odmowa bez LLM). Kolejność włączania: `out_of_scope`/`clarify` → `lookup` → `comparison` → `procedural` → `overview`.

1. **6 klas z propozycji, włączane po kolei (rekomendowane)** — każda z inną ścieżką; włączamy tylko te, które w benchmarku dają zysk.
2. **3 klasy: wyszukaj, doprecyzuj, odmów** — tylko bramka przed wyszukiwaniem, jedna ścieżka wyszukiwania.
3. **4 klasy: lookup, procedural, comparison, poza zakresem** — bez `overview` i `clarify` na start.

**Odpowiedź:** —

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

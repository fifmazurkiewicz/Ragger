# Ragger — wizja projektu

## Po co

Ragger to samodzielny serwis RAG, który po prostu działa: przyjmuje dokumenty,
a na pytanie zwraca właściwe fragmenty z cytatami i odpowiedź opartą wyłącznie
na nich albo jawne „nie wiem”. Jakość mierzymy benchmarkiem, a nie na oko.

## Charakter projektu

Lokalna pokazówka i projekt do nauki, uruchamiana tylko na moim komputerze.
Nie będzie publiczna ani komercyjna. Zabezpieczenia są więc proste, ale
uprawnienia do dokumentów (D-02) działają naprawdę, bo to część tego, co
pokazujemy.

## Dla kogo

- **Użytkownik:** loguje się, wrzuca dokumenty, przeszukuje swoje i swoich grup.
- **Admin:** zarządza użytkownikami (w tym resetuje im hasła), grupami i wszystkimi dokumentami.
- **Aplikacje** (pierwsza: SimplyBot, bankowy voicebot) korzystają z Raggera
  przez API.

## Zakres pierwszej wersji

- PDF przez Docling, korpus startowy: TOiP polskich banków.
- Hybrid search: BM25 + kNN (dense) w Qdrant, fuzja RRF, cross-encoder reranker.
- Odpowiedź generowana przez LLM z cytatami.
- Prosty frontend do sprawdzania jakości wyszukiwania.
- Endpoint dla innych aplikacji.

Poza pierwszą wersją: Excel, CSV, bazy SQL.

Jakość, eksperymenty i routing (Langfuse, Promptfoo, golden set, router):
[`docs/quality-vision.md`](quality-vision.md).

## Kluczowe decyzje

Ta tabela jest kanonicznym rejestrem decyzji. Tablica roadmapy tylko ją
wyświetla. Statusy: `Przyjęta` · `Do benchmarku` · `Do potwierdzenia` · `Odrzucona`.

| ID | Obszar | Decyzja | Status | Data | Uzasadnienie / uwagi |
|---|---|---|---|---|---|
| D-01 | Logowanie | Prosty login + hasło (hash argon2, sesja w cookie); bez weryfikacji maila i samodzielnego resetu | Przyjęta | 2026-11-28 | Lokalna pokazówka, bez ekspozycji publicznej (D-17) |
| D-02 | Uprawnienia | Dokument prywatny albo grupowy; user widzi swoje i swoich grup, admin wszystko; filtr ACL egzekwowany po stronie serwera w Qdrant | Przyjęta | 2026-11-28 | Izolacja danych między użytkownikami |
| D-03 | Grupy | Grupy i członkostwo zarządza tylko admin | Przyjęta | 2026-11-28 | Potwierdzone przez właściciela |
| D-04 | Metadane | SQLite (użytkownicy, grupy, dokumenty, joby ingestu); wektory w Qdrant | Przyjęta | 2026-11-28 | Najprostszy start; migracja do Postgresa przy wdrożeniu wielu instancji |
| D-05 | Źródła danych | Na start tylko PDF przez Docling; korpus TOiP. Excel/CSV/SQL później | Przyjęta | 2026-11-28 | Dane dopiero zbieramy |
| D-06 | Chunking | Strukturalny (sekcje Docling, tabele bez rozcinania) i strukturalny + kontekst LLM; testujemy też Docling + LLM + OCR | Do benchmarku | 2026-11-28 | Wybór po pomiarach |
| D-07 | Fleksja PL / BM25 | Porównać lematyzację + BM25, stemming i sparse z bge-m3 | Do benchmarku | 2026-11-28 | Wybór po pomiarach |
| D-08 | Fuzja i rerank | Prefetch BM25 ‖ kNN → RRF → top ~30 → reranker przez API OpenRoutera (D-25) → top 5 | Przyjęta | 2026-11-28 | RRF bez strojenia wag; reranker zmieniony przez Q-07 |
| D-09 | Wektory | Qdrant (named vectors dense + sparse) | Przyjęta | 2026-11-28 | Natywny hybrid search, mały RAM |
| D-10 | LLM | OpenRouter do generowania odpowiedzi i kroków agentowych | Przyjęta | 2026-11-28 | Jeden klucz, łatwa podmiana modeli w benchmarku |
| D-11 | Frontend | React + Vite (Tailwind): logowanie, upload PDF, pytanie → odpowiedź + fragmenty ze score każdego etapu, panel admina | Przyjęta | 2026-11-28 | Spójne z frontendem Rag_benchmark |
| D-12 | API dla aplikacji | Klucz API per aplikacja (`X-API-Key`), przypisany do grup przez admina; rate limit, rotacja | Przyjęta | 2026-11-28 | SimplyBot i webhook ElevenLabs widzą tylko swoje grupy |
| D-13 | Interfejsy | `/search` (fragmenty z cytatami), `/answer` (odpowiedź z cytatami albo „nie wiem”), serwer MCP — wszystkie ze streamingiem (SSE; MCP przez Streamable HTTP) | Przyjęta | 2026-11-28 | Niższa odczuwalna latencja, zwłaszcza dla voicebota |
| D-14 | Embeddingi (kNN) | text-embedding-3-large przez API na start; lokalne bge-m3/e5 jako kandydaci w benchmarku | Przyjęta | 2026-11-28 | Zero infrastruktury; uwaga: treść dokumentów wychodzi do dostawcy |
| D-15 | Agentic | Najpierw pipeline (hybrid + rerank + `/answer`), potem warstwa agentowa (rewrite, filtry, pętla ≤3 kroki) — włączana, gdy benchmark pokaże zysk | Przyjęta | 2026-11-28 | Mierzalny zysk przed kosztem i latencją |
| D-16 | Uruchamianie | Lokalnie przez docker-compose; dla webhooka ElevenLabs tunel; wdrożenie później | Przyjęta | 2026-11-28 | Wybór właściciela |
| D-17 | Charakter | Lokalna pokazówka: serwisy nasłuchują na localhost, brak publicznego wdrożenia; wyjątek to tunel tylko dla webhooka ElevenLabs, chroniony kluczem API | Przyjęta | 2026-11-28 | Uzasadnia uproszczone logowanie |
| D-18 | Reset haseł | Admin ustawia nowe (tymczasowe) hasło użytkownikowi; użytkownik może zmienić swoje hasło po zalogowaniu | Przyjęta | 2026-11-28 | Zamiast resetu mailem |
| D-19 | Zakres | Co dokładnie wchodzi w MVP, a co w P1? → Rdzeń + logowanie: MVP: login, upload PDF, hybrid + rerank, `/search` i `/answer` ze streamingiem, playground. P1: grupy i ACL w UI, klucze API, SimplyBot, MCP, agentic, bramka benchmarku. Pole ACL w Qdrant od pierwszego dnia. | Przyjęta | 2026-11-28 | Odpowiedź na Q-01 |
| D-20 | Dane | Jaki korpus na MVP? → Własna odpowiedź: Zaczynamy od PDF; nie ma z góry ustalonego korpusu — użytkownik sam wrzuca i indeksuje dokumenty, które chce przeszukiwać (TOiP tylko jako przykładowe dane do testów). | Przyjęta | 2026-11-28 | Odpowiedź na Q-02 |
| D-21 | Jakość | Jak budujemy golden set do benchmarku? → LLM generuje, Ty weryfikujesz: ~150 kandydatów z chunków, akceptacja w playgroundzie, cel ~80 zweryfikowanych par. | Przyjęta | 2026-11-28 | Odpowiedź na Q-03 |
| D-22 | Wyszukiwanie | Domyślny BM25 dla polskiego w MVP (zanim zdecyduje benchmark) → Lematyzacja spaCy + BM25: przewidywalne i łatwe do debugowania w playgroundzie (widać lematy). | Przyjęta | 2026-11-28 | Odpowiedź na Q-04 |
| D-23 | Architektura | Jak przetwarzamy ingest w tle? → Kolejka w procesie + tabela jobów SQLite: zero dodatkowych serwisów, postęp przez SSE. | Przyjęta | 2026-11-28 | Odpowiedź na Q-05 |
| D-24 | Dane | Docling i OCR w MVP → Docling bez OCR, OCR jako wariant: szybki domyślny ingest; OCR i LLM vision jako warianty w benchmarku (P1). | Przyjęta | 2026-11-28 | Odpowiedź na Q-06 |
| D-25 | Wyszukiwanie | Gdzie liczy się reranker? → Własna odpowiedź: Na razie wszystko przez API OpenRoutera (bez lokalnych modeli): reranking LLM-em (listwise, jak adapter openrouter w Rag_benchmark) albo natywny endpoint rerank, jeśli OpenRouter go udostępnia — do sprawdzenia przy IDX-05. Lokalny bge-reranker-v2-m3 tylko jako kandydat w benchmarku. | Przyjęta | 2026-11-28 | Odpowiedź na Q-07; sprawdzone 2026-11-28: OpenRouter ma natywny `POST /api/v1/rerank` (np. `cohere/rerank-v3.5`), Basala w OpenRouterze nie ma |
| D-26 | Generowanie | Domyślny model odpowiedzi (OpenRouter) → Własna odpowiedź: Domyślnie Gemini 3.8 Flash przez OpenRouter; dokładne ID modelu do potwierdzenia w katalogu OpenRouter; model zmienialny per zapytanie. | Przyjęta | 2026-11-28 | Odpowiedź na Q-08; ID potwierdzone w katalogu: `google/gemini-3.8-flash` |
| D-27 | Architektura | Układ repozytorium → Monorepo `backend/` + `frontend/`: jedno `docker compose up`, wspólna roadmapa. | Przyjęta | 2026-11-28 | Odpowiedź na Q-11 |
| D-28 | Generowanie | Format cytatów w odpowiedzi → Numery [1] + lista źródeł z dokumentem i stroną: w UI klikalne, podświetlają fragment; SimplyBot dostaje osobne pole `sources`. | Przyjęta | 2026-11-28 | Odpowiedź na Q-12 |
| D-29 | Uprawnienia | Kto może wrzucać dokumenty do grupy? → Każdy członek grupy: członek wrzuca dokumenty do swoich grup; admin może usuwać. | Przyjęta | 2026-11-28 | Odpowiedź na Q-10 |
| D-30 | Jakość | Jak Ragger łączy się z Rag_benchmark? → Własna odpowiedź: Na razie benchmark nie będzie osobną aplikacją; forma (moduł w Raggerze, CLI, integracja z Rag_benchmark) do omówienia w kolejnych krokach — patrz Q-13. | Przyjęta | 2026-11-28 | Odpowiedź na Q-09 |
| D-31 | Obserwowalność | Langfuse: trace'y per etap pipeline'u, zarządzanie promptami (wersje + etykiety), datasety, eksperymenty, ewaluacja | Przyjęta | 2026-11-28 | Wybór właściciela; hosting w Q-14 |
| D-32 | Testy promptów | Promptfoo jako runner testów promptów (prompty z `langfuse://`, provider = Ragger HTTP); przeglądarka `promptfoo view` | Przyjęta | 2026-11-28 | Wybór właściciela |
| D-33 | Benchmark | Golden set 50–100 przypadków; jedna komenda daje werdykt poprawa / bez zmian / regresja per etap (wyszukiwanie, rerank, odpowiedź) | Przyjęta | 2026-11-28 | Zastępuje wcześniejszy pomysł na formę benchmarku; szczegóły w Q-13, Q-15 |
| D-34 | Routing | Router zapytań w Raggerze (klasy → ścieżki) i w SimplyBot (intencje). SimplyBot wysyła zapytanie + grupy dokumentów, a Ragger routuje sam (SimplyBot D-29) | Przyjęta | 2026-11-28 | Zaktualizowane po odpowiedzi w SimplyBot Q-14 |
| D-35 | Infrastruktura | Langfuse: self-hosted czy Cloud? → Langfuse Cloud (darmowy plan): zero infrastruktury; trace'y i prompty u dostawcy. | Przyjęta | 2026-11-28 | Odpowiedź na Q-14 |
| D-36 | Wyszukiwanie | Co rozumiemy przez „Basal”? → Własna odpowiedź: Basal (https://basal.si5.pl, github.com/rkinas/basal, Apache 2.0): lokalny model decyzyjny PL/EN (rodzina basal-2.0 na bazie Bielika: mini 1.5B, 4.5B, max 11B), serwer basal-serve z endpointami /v1/decisions i /v1/basal oraz MCP. Zwraca wybór z opcji podanych w zapytaniu, z prawdopodobieństwami i skalibrowaną pewnością; NIE generuje tekstu i NIE jest klasycznym rerankerem. W Mac działa przez MLX/MPS. | Przyjęta | 2026-11-28 | Odpowiedź na Q-16 |
| D-37 | Warstwa decyzyjna | Zamiast lokalnego Basal (nie odpalamy na Macu, brak w OpenRouterze): **Jev (TypeSafe) przez OpenRouter Decisions API** (`POST /api/alpha/decisions`, model `typesafe/jev-1.14`). Router = `choice` z prawdopodobieństwami; rank = jedno `noul` „czy fragment odpowiada na pytanie?” na kandydata w jednym zapytaniu, sortowanie w kodzie. Jakość dla PL do sprawdzenia w benchmarku | Do benchmarku | 2026-11-28 | Natywnego `rank` w OpenRouterze nie ma; cena ok. $0.042 / 1M tokenów wejścia, wyjście darmowe; API w fazie alpha |
| D-38 | Jakość | Kryteria werdyktu „poprawa / regresja” → Tolerancje per etap + przypadki, które się zmieniły: regresja, gdy metryka spadnie poniżej tolerancji albo ≥3 przypadki przejdą z „dobrze” na „źle”; raport wymienia te przypadki. | Przyjęta | 2026-11-28 | Odpowiedź na Q-15 |
| D-39 | Jakość | Gdzie jest kanoniczny golden set? → YAML w repo + sync do Langfuse i promptfoo: `bench/golden/*.yaml` w gicie; skrypt tworzy dataset w Langfuse i testy promptfoo. Zmiany przez PR. | Przyjęta | 2026-11-28 | Odpowiedź na Q-13 |
| D-40 | Generowanie | Jak wydajemy nowe wersje promptów? → `staging` → testy → `production`: przeniesienie etykiety `production` dopiero po werdykcie „poprawa” albo „bez zmian”. | Przyjęta | 2026-11-28 | Odpowiedź na Q-20 |
| D-41 | Wyszukiwanie | Reranker: który wariant domyślny do czasu benchmarku? → Własna odpowiedź: Na start rerank = Jev noul na fragment przez OpenRouter (jedno pytanie na kandydata w jednym zapytaniu, sortowanie po P(tak)). Klasyczny reranker przez OpenRouter (np. cohere/rerank-v3.5) jeszcze rozważamy. Na natywny /rerank lub /rank w Jev nie czekamy — jeśli go nie ma, odpuszczamy ten wątek. | Przyjęta | 2026-11-28 | Odpowiedź na Q-19 |
| D-42 | Monitoring | Na co dzień: (1) podgląd każdego zapytania w Langfuse z czasem i kosztem per etap, (2) automatyczna ocena próbki zapytań przez LLM-sędziego (np. co 10.), (3) kciuk 👍/👎 w UI — złe odpowiedzi jako kandydaci do golden setu, (4) alerty o błędach w Sentry (serwis, OpenRouter, Qdrant) | Przyjęta | 2026-11-28 | Wybór właściciela |
| D-43 | Basal | Na start budujemy bez Basal (warstwa decyzyjna przez API, Jev w OpenRouterze). Basal lokalnie sprawdzimy później jako osobny eksperyment: porównanie z Jev na tych samych przypadkach (trafność, latencja na Macu, obciążenie) | Przyjęta | 2026-11-28 | Decyzja właściciela |
| D-44 | Modele | Bez lokalnych modeli na start: wszystko przez OpenRouter | Przyjęta | 2026-11-28 | Decyzja właściciela (PolDense i Basal później, lokalnie) |
| D-45 | Rerank | Start: `cohere/rerank-5-fast` przez `POST /api/v1/rerank`. Warianty w benchmarku: `cohere/rerank-5-pro`, Jev `noul` na fragment. Zastępuje start z Jev z odpowiedzi na Q-19 | Do benchmarku | 2026-11-28 | Najszybsza wersja Cohere (32K kontekstu, wielojęzyczny); BGE w OpenRouterze jest tylko embeddingiem |
| D-46 | Embeddingi | Start: `baai/bge-m3` (1024 wymiary, ok. $0.01 / 1M tokenów). Wariant w benchmarku: `openai/text-embedding-3-large` (zmienia D-14) | Do benchmarku | 2026-11-28 | Ok. 13 razy taniej, mniejsze wektory w Qdrant; jakość dla PL rozstrzygnie benchmark |
| D-47 | Pre-filter | Przed rerankerem model decyzyjny („jev-class”) przez OpenRouter Decisions API: `noul` „czy fragment odpowiada na pytanie?” na każdego z ~30 kandydatów w jednym zapytaniu → top ~10 → `cohere/rerank-5-fast` → top 5. Rozszerza D-37 i D-45 | Przyjęta | 2026-11-28 | Decyzja właściciela |
| D-48 | Pre-filter: model | Start: `nace-ai/drex-max` (najrówniej wysoko w 4 rankingach, Werdykt PL 87,2 i RAG 99,6%). Warianty w benchmarku: `liquid/d1.2-ultra`, `perplexity/pplx-decider-v1.2`, `typesafe/jev-1.14`, `google/gemini-decision-1` | Przyjęta | 2026-11-28 | Rankingi zewnętrzne, częściowo od dostawców; decyduje nasz golden set; potwierdzone przez właściciela: start z Drex Max, pozostałe modele jako warianty benchmarku |
| D-49 | RRF | RRF liczone w kodzie Raggera (nie w Qdrant): BM25 top 50 i kNN top 50 pobierane jednym zapytaniem batch, `RRF(d) = Σ w / (k + rank)`, k = 60, wagi 1/1 → top 30. Pozycje z obu list trafiają do trace'u; `k`, wagi i limity strojone w benchmarku | Przyjęta | 2026-11-28 | Qdrant przy fuzji zwraca tylko wynik końcowy, a ewaluacja per etap potrzebuje obu list |
| D-50 | Pre-filter → rerank | Drex Max przepuszcza kandydatów z P(tak) ≥ próg (start 0,5, kalibracja na golden secie; min 5, max 30). **Cohere rankuje wszystkich, którzy przeszli**, bez sztywnego top 10; do LLM trafia top 5 po Cohere. Fallbacki: bez Drex Max → Cohere na top 30; bez Cohere → kolejność Drex Max/RRF. Zmienia „top ~10” z D-47 | Przyjęta | 2026-11-28 | Decyzja właściciela: Cohere na wszystkich dokumentach z modelu decyzyjnego |
| D-51 | Ewaluacja per etap | Dla każdego golden case'u zapisujemy, czy oczekiwany dowód jest w BM25, kNN, RRF, czy przepuścił go Drex Max, na którym miejscu postawił go Cohere, czy trafił do kontekstu LLM i czy został zacytowany. Metryki: hit@1/5/10, recall@k, MRR, nDCG@10 na każdym etapie; RAGAS i DeepEval (metryki kontekstowe na każdej liście kandydatów, metryki odpowiedzi na końcu) | Przyjęta | 2026-11-28 | Decyzja właściciela; szczegóły w `quality-vision.md` §3–4 |
| D-52 | Langfuse | Zastosowanie: tracing (span per etap), scores (flagi `hit_*`, metryki, 👍/👎, sędziowie online), datasets (golden z repo), experiments (przebieg = konfiguracja), prompt management (etykiety), LLM-as-judge online (~10%), annotation queues (golden, 👎, rozbieżni sędziowie), dashboardy (latencja, koszt, fallbacki) | Przyjęta | 2026-11-28 | Propozycja z `quality-vision.md` §5 |
| D-53 | Podgląd ingestu | Widok dokumentu w Ragger UI: (1) kroki ingestu z czasem, liczbami i ostrzeżeniami (parsowanie Docling, wykryte tabele, strony bez tekstu, chunking, lematyzacja, embeddingi, zapis do Qdrant, koszt); (2) lista chunków z numerem strony, ścieżką sekcji, typem (tekst/tabela), liczbą tokenów i lematami BM25; (3) podświetlenie chunka w podglądzie Markdown z Docling i odwrotnie. Dashboard Qdrant (`localhost:6333/dashboard`) zostaje do podglądu surowych punktów i payloadów | Przyjęta | 2026-11-28 | Sam dashboard Qdrant pokazuje punkty, ale nie strukturę dokumentu ani powiązania chunk ↔ strona |
| D-54 | Katalog dokumentów | Katalog = lista dokumentów własnych i dokumentów grup użytkownika (admin: wszystkie): nazwa, miejsce (mój katalog / grupa), status ingestu, wersja, liczba chunków, data, rozmiar; filtrowanie, wyszukiwanie po nazwie, zakładka „Kosz” | Przyjęta | 2026-11-28 | Wymóg właściciela |
| D-55 | Usuwanie | Usunięcie dokumentu w Raggerze (właściciel, członek grupy dla dokumentu grupowego, admin) usuwa w jednej operacji plik, metadane i wszystkie jego chunki z Qdrant (filtr po `doc_id`). Golden case'y wskazujące na dokument są oznaczane do przeglądu, nie usuwane. Znaczenie „katalogu” do potwierdzenia w Q-21 | Przyjęta | 2026-11-28 | Bez osieroconych chunków w wynikach |
| D-56 | Podmiana dokumentu | Dokument ma stabilne `doc_id`. Wgranie pliku o tej samej nazwie w tym samym miejscu (właściciel lub grupa) albo akcja „Zastąp nową wersją” tworzy nową wersję tego samego dokumentu, a nie kopię. Identyczny hash → nic się nie dzieje. Inny hash → ingest nowej wersji obok starej, po sukcesie atomowa podmiana i usunięcie starych chunków; błąd ingestu zostawia starą wersję. Historia wersji (numer, hash, data, kto) w SQLite, w Qdrant tylko bieżąca wersja | Przyjęta | 2026-11-28 | Wymóg właściciela: update zamiast duplikatów |
| D-57 | Grafy (przyszłość) | Graf encji i powiązań między dokumentami (GraphRAG) i jego wizualizacja jako etap P2, gdy dokumenty tego wymagają (np. regulaminy z odwołaniami, powiązane produkty). Decyzja po benchmarku na pytaniach wieloskokowych | Do potwierdzenia | 2026-11-28 | Pomysł właściciela na przyszłość |
| D-58 | Dokumenty | Co znaczy „usunięcie dokumentu z katalogu”? → Katalog w Raggerze + kosz na 30 dni: dokument od razu niewidoczny w wyszukiwaniu, do przywrócenia bez ponownego ingestu. | Przyjęta | 2026-11-28 | Odpowiedź na Q-21; Katalog = lista własnych dokumentów i dokumentów grup; usunięcie z potwierdzeniem; kosz na 30 dni. |
| D-59 | Upload | Przy dodawaniu użytkownik wybiera miejsce: **mój katalog** (prywatny) albo **grupa** (jedna lub kilka, do których należy). Można dodać **wiele plików naraz**; każdy plik ma własny status i job, a błąd jednego nie zatrzymuje reszty | Przyjęta | 2026-11-28 | Wymóg właściciela |
| D-60 | API indeksowania | API do indeksowania danych dla UI i innych aplikacji: `POST /v1/documents` (wiele plików, `target`, `external_id`), `PUT /v1/documents/{id}` (nowa wersja), katalog, chunki, ślad ingestu, kosz/przywrócenie/trwałe usunięcie, joby z SSE; `POST /v1/records` (dane bez pliku) w P1. Projekt w `docs/ingest-api.md` | Przyjęta | 2026-11-28 | Wymóg właściciela |
| D-61 | Kosz | Usunięcie z potwierdzeniem przenosi dokument do kosza na 30 dni: natychmiast znika z wyszukiwania, można go przywrócić bez ponownego ingestu, po 30 dniach trwałe usunięcie pliku, metadanych i chunków. Doprecyzowuje D-55 | Przyjęta | 2026-11-28 | Odpowiedź na Q-21 |
| D-62 | Wyszukiwanie | Router zapytań: jak klasyfikujemy? → Własna odpowiedź: Query router ma mieć aktualnie 3 klasy - decomposition jako pytania które zawierają wiele intencji user np. podaj mi liczbę kont w banku oraz podaj mi jaka jest jutro pogoda. Wyszukiwarka musi znaleźć te dwie intencje w dokumentach tj. rozbić na poszczególne zapytania (agentic rag) pytanie o różnych tematykach - to jeszcze możemy przegadać. Kolejna klasa to zwykle retrieve - user zadał pytanie np. ile kosztuje przelew krajowy? robimy zwykły flow wyszukirki oraz klasa taka zwykła rozmowa jak emo | Przyjęta | 2026-11-28 | Odpowiedź na Q-17 |
| D-63 | Wyszukiwanie | Klasy zapytań w Raggerze → Własna odpowiedź: coś takiego ale jeszcze weź pod uwagę że zawsze robimy bm25+ knn, 3 klasy: wyszukaj, doprecyzuj, odmów tylko bramka przed wyszukiwaniem, jedna ścieżka wyszukiwania. | Przyjęta | 2026-11-28 | Odpowiedź na Q-18 |
| D-64 | Router | Router: jak łączę Twoje odpowiedzi na Q-17 i Q-18? → 5 klas: retrieve, decompose, clarify, chitchat, refuse: retrieve: jedna ścieżka; decompose: rozbicie na podpytania i ta sama ścieżka dla każdego; clarify: prośba o doprecyzowanie; chitchat: krótka rozmowa bez wyszukiwania; refuse: poza zakresem (np. pogoda), grzeczna odmowa. | Przyjęta | 2026-11-28 | Odpowiedź na Q-22 |
| D-65 | Router | Router w MVP czy w P1? → Bramka w MVP, decomposition w P1: szybko widać korzyść (brak zbędnych wyszukiwań); rozbijanie pytań, gdy podstawowy pipeline jest zmierzony. | Przyjęta | 2026-11-28 | Odpowiedź na Q-23 |
| D-66 | Generowanie | Kiedy Ragger mówi „nie wiem”? → Bramka + LLM: brak kandydatów po Drex Max lub niski score Cohere → „nie wiem” bez wywołania LLM; inaczej LLM może jeszcze odmówić: progi strojone na case'ach `must_abstain`. | Przyjęta | 2026-11-28 | Odpowiedź na Q-25 |
| D-67 | API | Pytania z kontekstem rozmowy („a w banku B?”) → Własna odpowiedź: SimplyBot korzysta z Raggera jako z wyszukiwarki, Sam w sobie Ragger jest aplikacją RAG z llm czyli chat botem. Do omówienia frontend ale tak musi być historia rozmowy, musi być na pewno możliwość wypowiedzenia zapytania i konwersacji przez ui Raggera | Przyjęta | 2026-11-28 | Odpowiedź na Q-26 |
| D-68 | Jakość | Potwierdzenie zastosowania Langfuse (D-52) → Własna odpowiedź: Wszystko co możemy to logujemy i sprawdzamy możliwości Langfuse'a | Przyjęta | 2026-11-28 | Odpowiedź na Q-27 |
| D-69 | Wyszukiwanie | Jak ustalamy próg Drex Max? → Własna odpowiedź: Próg 0,75 z jeva | Przyjęta | 2026-11-28 | Odpowiedź na Q-28 |
| D-70 | Ingest | Domyślny rozmiar chunka → Własna odpowiedź: Zarekomenduj najlepszą liczbę - w tym procesie moglibyśmy wykorzystać llm do indeksacji. dODATKOwo jakie są najlepsze praktyki? | Przyjęta | 2026-11-28 | Odpowiedź na Q-29 |
| D-71 | Generowanie | Styl odpowiedzi: UI vs SimplyBot (głos) → Własna odpowiedź: SimplyBot zawsze /search, endpoint /answer zwraca odpowiedz na podstawie promptu Raggera. SimpltyBot w ustawieniach powinien mieć głos jaki wybieramy z elhvenlabsa oraz tempo odpowiedzi oraz jak chcemy generować odpowiedz i swój własny prompt | Przyjęta | 2026-11-28 | Odpowiedź na Q-30 |
| D-72 | Uprawnienia | Zakres wyszukiwania: w czym szukamy domyślnie? → Domyślnie wszystko, do czego mam dostęp, z opcjonalnym zawężeniem `scope`: w UI wybór katalogów i grup obok pola pytania. | Przyjęta | 2026-11-28 | Odpowiedź na Q-31 |
| D-73 | Sugestia zakresu (pomysł) | Model decyzyjny (Drex Max `choice`) podpowiada użytkownikowi, w której grupie lub katalogu szukać: klasyfikacja zapytania na obszary, do których użytkownik ma dostęp (opisy grup jako opcje). Podpowiedź, nie twardy filtr. **Odłożone, na razie nie realizujemy** | Do potwierdzenia | 2026-11-28 | Pomysł właściciela przy Q-31 |
| D-74 | Router | Decomposition: jak składamy odpowiedź z kilku podpytań? → Każde podpytanie osobno, odpowiedź w sekcjach, maks. 3 podpytania: czytelne i łatwe do zmierzenia per podpytanie; „nie wiem” lub odmowa tylko dla danej części. | Przyjęta | 2026-11-28 | Odpowiedź na Q-24 |
| D-75 | Ragger jako chatbot | Ragger to aplikacja RAG z czatem: UI ma rozmowę z historią i odpowiedzi `/answer` (prompt Raggera). Historia trafia do przepisania pytania („a w banku B?”). Inne aplikacje (SimplyBot) używają `/search` jak wyszukiwarki. Zmienia Q-26 | Przyjęta | 2026-11-28 | Odpowiedź na Q-26 i Q-30; forma UI rozmów w Q-33 |
| D-76 | Langfuse | Logujemy wszystko, co się da, i sprawdzamy możliwości Langfuse; zastosowanie z D-52 przyjęte w całości | Przyjęta | 2026-11-28 | Odpowiedź na Q-27 (zamyka D-52) |
| D-77 | Próg Drex Max | Stały próg P(tak) = 0,75 zamiast kalibracji; benchmark i tak raportuje, ile dowodów odpada przy tym progu | Przyjęta | 2026-11-28 | Odpowiedź na Q-28 (zmienia „start 0,5” z D-50) |

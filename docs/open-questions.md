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

## Q-13 · Jaką formę ma benchmark w Raggerze?
- Zakres: P1
- Obszar: Jakość
- Status: Otwarte

**Biznes:** Benchmark ma pokazać, że wyszukiwanie jest dobre, i pilnować, żeby zmiany go nie psuły. Według D-30 nie będzie osobną aplikacją. Do omówienia w kolejnych krokach.

**Technika:** Golden set budujemy w playgroundzie (D-21). Metryki retrieval (hit_rate@k, MRR, nDCG) liczą się bez LLM, a metryki odpowiedzi (faithfulness) wymagają LLM-sędziego. Z Rag_benchmark można przenieść metryki i pomysł z cache'owaniem wyników po hashu konfiguracji.

1. **Moduł w Raggerze: CLI + zakładka w UI (rekomendowane)** — `ragger bench` uruchamia golden set na wybranych wariantach pipeline'u, a wyniki i porównanie widać w zakładce playgroundu. Mały podzbiór działa jako bramka w CI.
2. **Tylko CLI i raport** — skrypt generuje raport HTML/Markdown, bez UI.
3. **Rag_benchmark jako zewnętrzne narzędzie** — Ragger tylko wystawia API, a porównania robimy w Rag_benchmark.

**Odpowiedź:** —

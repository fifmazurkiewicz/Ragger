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
| D-08 | Fuzja i rerank | Prefetch BM25 ‖ kNN → RRF → top ~30 → cross-encoder bge-reranker-v2-m3 → top 5 | Przyjęta | 2026-11-28 | Standard, bez strojenia wag |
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

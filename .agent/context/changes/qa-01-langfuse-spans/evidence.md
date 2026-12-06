# Weryfikacja

Backend offline: 682 testy przeszły, 32 pominięte. Lokalny przebieg pominął moduł Docling CI, który może pobierać modele, i nie uruchamiał zewnętrznego Qdrant. Ruff, kontrola formatowania i strict mypy (63 moduły) przeszły. Zbudowano sdist i wheel. Testy API korzystają z ASGI, Langfuse i OpenRouter z MockTransport. Koszt 0 USD.

| Regresja | Obserwacja testowa |
|---|---|
| Odrzucony zakres, bramka lub dekompozycja traci ID pytania | Ten sam root w paczce, nagłówku i sekcjach, także 403 |
| Równoległe żądania wymieniają dane | Osobne paczki i spany, pytanie z syntetycznym kluczem zredagowane |
| Eksporter zawodzi | Timeout i błędy pojedynczych zdarzeń przy HTTP 207 zachowują SSE obu endpointów |
| Ranking lub fallback raportuje niewłaściwy wynik | ID, score i liczność pięciu etapów na rzeczywistym pipeline z atrapami |
| Brak rozliczenia w końcowym SSE | Osobne testy ramki rozliczeniowej i JSON oraz odrzucenia nieprawidłowych danych |
| Lokalny prompt zostaje przypisany wersji z Cloud | Identyfikacja cache, repo i override oraz rzeczywista wersja pobrana po etykiecie |

Czerwone testy przed implementacją obejmowały brak spanu BM25, brak root podczas bramki i rozbieżne identyfikatory dekompozycji. W niezależnej weryfikacji po poprawkach przeszło 16 testów `test_langfuse_*`. Nie wysyłano zdarzeń do żywego projektu.

Diagram QA-01 przeszedł validate, deliver, strict check i browser-check w Chrome. Wynik automatyczny w docs/architecture/qa-01-langfuse.finalize-summary.json.

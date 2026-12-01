# RT-04 — podpięcie dekomponera

Goal/spec: polecenie właściciela FAZA 2, 2026-12-01; roadmap RT-04.
Scope: tylko ten worktree, feat/rt-04-answer od origin/main; bez AUTH-07/ING-09.

Decyzja: klasa decompose uruchamia QuestionDecomposer raz. Wynik jednej części
(lub fallback) uruchamia oryginalne pytanie starą ścieżką. 2–3 części mają osobną
klasyfikację/bramkę i pełne search (rewrite, ACL, retrieval, fusion, Drex, rerank),
próg abstencji i generator. Nie ma rekurencyjnego rozbijania części.
Scope walidujemy przed dekompozycją. Historia jest przepisywana raz przed routingiem. Udany rewrite daje samodzielne
pytanie do klasyfikacji/dekompozycji; brak rewrite zachowuje regułową bramkę.
Podpytania klasyfikujemy osobno bez ponownego rewrite. Jeden zapis tury z całym wynikiem.

SSE: jeden fragments z globalną numeracją oraz metadanymi części; opcjonalne
tokeny emitowane po zwalidowaniu danej sekcji (buforowanie usuwa ryzyko rozbicia
cytatu między tokenami), jeden answer i done. answer.sections ma lokalne cytaty;
answer.text/sources globalne dla zgodności z frontendem. abstain = wszystkie
sekcje abstain. Awaria search pozostaje bezpiecznym HTTP 503 przed rozpoczęciem
SSE, bez zapisu niepełnej tury. Odmowa i brak dowodów dotyczą tylko własnej części.

Alternatywa: równoległy fan-out i surowe tokeny — odrzucona: więcej złożoności,
problemy numeracji i walidacji. Sekwencyjnie maks. trzy pipeline'y, bez retry.
Nie dodajemy zależności, konfiguracji ani telemetrii.

## Ryzyka (docs/testing-strategy.md D-116; roadmap RT-04)

| Scenariusz | Wpływ | Prawdopodobieństwo | Weryfikacja |
|---|---|---|---|
| Pominięta część lub jej dowody zastąpione inną | średni | wysokie | API offline 2/3 części, różne źródła, lokalne/globalne cytaty |
| Brak dowodów/odmowa jednej części blokuje pozostałe | średni | wysokie | API mieszane i wszystkie abstain, próg słabych dowodów |
| Obcy zakres uruchamia płatne operacje lub zwraca dane (abuse) | wysoki | średnie | API 403 przed fan-out, zachowanie principala/scope; istniejące testy Qdrant bez zmian |
| Dekompozycja psuje pojedyncze pytanie/follow-up | średni | średnie | fallback i jedna część + istniejące testy answer/gate/rewrite |
| Błąd providera/SSE zapisuje niepełną turę lub ujawnia treść | wysoki | niskie | API bezpieczny 503, testy walidacji generatora i dekomponera |

Oceny nie obniżają ustalonej głębokości. Brak live OpenRouter, sieć blokowana przez conftest.

## Wykonanie

- [x] Dodać testy API offline w backend/tests/test_answer_decomposition.py; uruchomić red.
- [x] Wpiąć komponent w main.py; zachować klasę routingu w answer_api.py;
      obsłużyć złożoną odpowiedź w answer_decomposition.py.
- [x] Green: testy answer/decompose/conversations; ruff, mypy, build, backend suite.
- [x] Zaktualizować RT-04 i po nim roadmap-kanban; diagram Archify source + HTML.
- [x] Przegląd implementacji z niezależnym reviewerem; zapisać evidence i dispositions.
- [ ] Sprawdzić wynik CI PR #191. Commit i push bez force wykonane; bez merge.

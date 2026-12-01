# RT-04: `/v1/answer` i pytania złożone

Router `decompose` uruchamia istniejący `QuestionDecomposer` raz (maks. 3 części).
Jedna część lub błąd providera zachowuje dotychczasową ścieżkę pytania użytkownika.
Historia rozmowy jest przepisywana raz przed routingiem; dopiero samodzielny wynik
rewrite trafia do klasyfikatora. Bez rewrite zostaje regułowa bramka follow-up.

Dla 2–3 części każda otrzymuje własną klasę. `clarify`/`refuse` kończy swoją część
komunikatem, pozostałe korzystają z kompletnego `/v1/search` przy tym samym
principalu i zakresie. Nie ma rekurencyjnego rozbijania. Każda część niezależnie
stosuje próg abstencji i walidację cytatów generatora. Brak dowodów = „Nie wiem.”
Błąd retrievalu pozostaje HTTP 503 przed SSE; nie zapisujemy niepełnej tury.

## SSE

`fragments → token* → answer → done`, jeden główny trace w nagłówku i `done`.

- `fragments.query_class = decompose`, `results` łączy fragmenty z globalnymi rangami.
- `fragments.sections` zawiera `query` i lokalny SearchResponse (własna klasa,
  trace, lokalne rangi, metryki, degradacje). To pola addytywne.
- `answer` zachowuje dotychczasowe `text`, `sources`, `abstain`, `degraded`,
  `timings_ms`; dodatkowe `sections` zawiera listę lokalnych AnswerPayload z
  `query` i `query_class`. Numeracja cytatów w sekcjach zaczyna się od 1.
- Scalony `answer.text` ma numerowane nagłówki i globalne cytaty; `answer.sources`
  wskazuje te same numery i chunki co globalne `fragments.results`.
- `answer.abstain` jest true tylko gdy wszystkie części abstain/refuse/clarify.
- `stream_tokens=true`: sekcja emitowana jako token dopiero po otrzymaniu
  zwalidowanego AnswerComplete, nie surowe delty modelu. Połączone tokeny są
  identyczne z końcowym tekstem. Pojedyncza ścieżka streamuje jak dotychczas.
- Jedna tura rozmowy przechowuje oryginalne pytanie i cały scalony wynik.

Nie dodajemy wywołania syntezy LLM. Koszt rośnie do trzech pipeline'ów oraz
klasyfikacji części. Testy są offline; pomiar trafności na żywym modelu wykonuje właściciel.

Diagram: [HTML](../diagrams/rt-04-answer/rt-04-answer.html),
[edytowalne źródło](../diagrams/rt-04-answer/candidate.json).

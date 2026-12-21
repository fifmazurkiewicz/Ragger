# Langfuse w praktyce — co możemy zrobić w Raggerze i SimplyBocie

Stan na 2026-12-22. Funkcje Langfuse opisane na podstawie dokumentacji [langfuse.com](https://langfuse.com/docs),
czytanej tego dnia. Nazwy przycisków pochodzą z dokumentacji, nie z klikania w naszym projekcie.
Opis Raggera zakłada zmergowany [PR #244](https://github.com/fifmazurkiewicz/Ragger/pull/244); opis
SimplyBota dotyczy `main` z 2026-12-21 (`1f98a8a`). Żaden z nich nie został jeszcze sprawdzony na żywym Langfuse.

## 0. Najpierw trzy fakty

1. **16.11.2026 Langfuse Cloud wyłączył stare API** ([migracja](https://langfuse.com/faq/all/deprecated-api-migration)).
   Ślady wysyła się przez OTLP: `POST /api/public/otel/v1/traces`. Stare `POST /api/public/ingestion`
   przyjmuje już tylko oceny (`score-create`).
2. **Ragger po #244 używa OTLP. SimplyBot nie** — `bot_core/tracing.py` nadal wysyła na `/ingestion`,
   więc jego trace'y najpewniej nie docierają. To pierwsza rzecz do naprawy.
3. **Uwierzytelnianie:** Ragger używa Basic (klucz publiczny i tajny). Dzisiejsza
   [dokumentacja OTLP](https://langfuse.com/integrations/native/opentelemetry) opisuje Bearer z nagłówkiem
   `langfuse-project-id`. Czy Basic nadal działa, pokaże smoke
   ([`../eval/langfuse-live-smoke.md`](../eval/langfuse-live-smoke.md)); `status=401` w logu to sygnał.

### Limity planów ([cennik](https://langfuse.com/pricing))

| | Hobby (0 USD) | Core (29 USD/mies.) | Pro (199 USD/mies.) |
|---|---|---|---|
| Jednostki (trace, obserwacja, score) w cenie | 50 tys. | 100 tys., dalej płatne | 100 tys., dalej płatne |
| Dostęp do danych | 30 dni | 90 dni | 3 lata |
| Użytkownicy | 2 | bez limitu | bez limitu |
| Kolejki adnotacji | 1 | 3 | bez limitu |
| Alerty | 2 | 20 | 50 |

Szacunek z kodu (nie pomiar): jedno wyszukiwanie to około 11 jednostek, odpowiedź około 15. Na Hobby to
rząd 3–4 tys. zapytań miesięcznie.

---

## 1. Tracing: traces, spans, generations, sessions, users, tagi, metadata

**(a) Po co.** „Dlaczego bot odpowiedział klientowi źle?” Otwierasz jedną rozmowę i widzisz każdy krok:
co usłyszał, jak przepisał pytanie, które fragmenty znalazł, które odrzucił i co dostał model.
Przykłady: „ile kosztuje rozmowa”, „gdzie ucieka czas w turze głosowej”, „czy problem jest w wyszukiwaniu,
czy w generowaniu”.

**(b) Jak działa.** *Trace* to jedno żądanie, *obserwacje* to jego kroki (span albo *generation*, czyli
wywołanie modelu z tokenami i kosztem). *Session* skleja wiele trace'ów w rozmowę. Dochodzą *user*, *tagi*
(tylko do filtrowania, nie da się ich później zmienić) i *metadata*
([model danych](https://langfuse.com/docs/observability/data-model),
[sessions](https://langfuse.com/docs/observability/features/sessions),
[tags](https://langfuse.com/docs/observability/features/tags),
[metadata](https://langfuse.com/docs/observability/features/metadata)).

| Pole Langfuse | Atrybut OTLP | Ragger | SimplyBot |
|---|---|---|---|
| Session | `langfuse.session.id` | `X-Session-Id` / `X-Conversation-Id` / `conversation_id` | `sessionId = conversation_id` (stare API) |
| User | `langfuse.user.id` | tylko gdy przyjdzie `X-User-Id` | brak |
| Tagi | `langfuse.trace.tags` | `app:<app_name>` z klucza API | kanał (voice/chat) |
| Metadata | `langfuse.trace.metadata.*`, `langfuse.observation.metadata.*` | etapy, liczniki, flagi, `request_id` | intencja, trasa, pewność |
| Input/Output | `langfuse.observation.input` / `.output` | pełna treść (D-138) | po redakcji PII (D-83) |
| Koszt i tokeny | `...usage_details`, `...cost_details` | z odpowiedzi OpenRouter | koszt klasyfikacji |
| Środowisko, wydanie | `langfuse.environment`, `langfuse.release` | **brak** | `environment` |

Obserwacje Raggera: `v1/search` lub `v1/answer`, `router`, `query_rewrite`, `decompose`, `bm25`, `knn`,
`rrf`, `gemini_decisions`, `rerank`, `agent_step`, `grounding`, `llm`, `search_outcome`, `answer_outcome`.

**Czego brakuje**
- SimplyBot: przejścia na OTLP (identyfikator trace'u musi mieć 32 znaki hex; sesją zostaje `conversation_id`).
- SimplyBot: wysyłania do Raggera `X-Conversation-Id` i `X-Request-Id` (dziś wysyła tylko `Accept` i klucz).
  Bez tego sesje bota i wyszukiwania się nie połączą.
- Obu: `user.id`, `release` (git SHA). Ragger: `environment`.
- Ślady bota i Raggera to osobne trace'y. Jeden wspólny wymagałby propagacji `traceparent`.

**Zmiana u nas w treści:** Ragger wysyła pełną treść, SimplyBot redaguje PII. Jeśli właściciel chce mieć
tak samo po obu stronach, to osobna decyzja dla SimplyBota.

**(c) Krok po kroku**
1. Wybierz projekt. Na górze ustaw zakres czasu i środowisko („Env”).
2. **Tracing** → filtr `tags:(app:<nazwa>)` pokazuje ruch jednej aplikacji.
3. Kliknij trace → drzewo obserwacji; przy każdej Input, Output, Metadata, czas i koszt.
4. Znacznik **session** w nagłówku trace'u pokazuje całą rozmowę, tura po turze.
5. Widok **Users** pokazuje liczbę trace'ów, tokeny i koszt na użytkownika.
6. Pasek filtrów (`session:`, `user:`, `metadata.abstain:true`) wymaga na Cloud włączonego podglądu v4
   ([opis](https://langfuse.com/docs/observability/features/filter-search-bar)).

---

## 2. Sessions dla rozmów głosowych i czatowych

**(a)** „Co klient przeszedł w całej rozmowie?”, „w której turze się poddał?”, „ile kosztuje rozmowa, nie
pojedyncze pytanie?”

**(b)** Wystarczy ten sam `session.id` na trace'ach z bota i z Raggera (ASCII, poniżej 200 znaków). Sesję
można ocenić i dodać do kolejki adnotacji. Dla głosu: audio nie wysyłamy (ADR 0001), tylko transkrypt;
czasy STT i TTS trzeba dodać jako osobne spany, jeśli mają być widoczne.

**(c)** Trace → znacznik session → przeczytaj tury → **Annotate** dla oceny całej rozmowy. Koszt rozmowy:
dashboard, widget tabelaryczny „Total cost” z grupowaniem po Session id (sekcja 7).

---

## 3. Prompt management: wersje, etykiety, A/B

**(a)** „Czy nowy prompt poprawił odpowiedzi?” oraz zmiana tonu głosowego bez wydawania kodu, z szybkim
powrotem do poprzedniej wersji.

**(b)** Prompt ma wersje i **etykiety** (`production`, `latest`, własne). Aplikacja pobiera
`GET /api/public/v2/prompts/{name}?label=...`
([wersje i etykiety](https://langfuse.com/docs/prompt-management/features/prompt-version-control)).
Rollback to przeniesienie etykiety `production`. Test A/B nie ma wbudowanego podziału ruchu: aplikacja sama
losuje między `prod-a` i `prod-b` ([A/B](https://langfuse.com/docs/prompt-management/features/a-b-testing)).
Ochrona etykiet jest płatna (Enterprise albo Pro z dodatkiem).

**U nas już jest:** Ragger pobiera etykietę `production` dla `answer`, `answer_voice`, `decompose`,
`query_rewrite`, `query_normalize`, `query_refine`. Kolejność: nadpisanie w panelu admina → Langfuse →
plik w `prompts/`. Wersja jest podpinana do generacji `llm`
([linkowanie](https://langfuse.com/docs/prompt-management/features/link-to-traces)).

**Czego brakuje**
- **Pamięć podręczna nie wygasa.** Po zmianie etykiety trzeba zrestartować backend (albo unieważnić cache
  przez zapis nadpisania). SDK Langfuse domyślnie odświeża co 60 s — do dorobienia.
- Instrukcje dla modeli decyzyjnych są w kodzie, nie w Langfuse.
- SimplyBot trzyma tylko skrót promptu klasyfikatora w metadanych.
- A/B wymaga losowania etykiety w kodzie.

**(c)**
1. **Prompts → New prompt**, nazwa dokładnie jak w repo (np. `answer_voice`), wklej treść z `prompts/`.
2. Zostaw zaznaczone „Set the production label” → **Create prompt**.
3. Zmiana: **New version** → porównaj w Playground → **Add label** → „Save and promote to production”.
4. Restart backendu. Sprawdź w trace'ie generacji `llm` odznakę z numerem wersji.
5. Zakładki **Linked Generations** i **Metrics** przy prompcie porównują wersje.

---

## 4. Playground

**(a)** „Co by odpowiedział model, gdybyśmy zmienili prompt albo model?” — bez programisty, na prawdziwym
przypadku z produkcji.

**(b)** Otwiera się z promptu albo wprost z generacji; kilka okien obok siebie, zmienne, narzędzia,
structured output ([Playground](https://langfuse.com/docs/prompt-management/features/playground)). Wymaga
[połączenia z modelem](https://langfuse.com/docs/administration/llm-connection). OpenRouter podłącza się
jako adapter OpenAI z własnym base URL. Koszt wywołań idzie z naszego klucza.

**(c)**
1. **Project Settings → LLM Connections → Add new LLM API key**: adapter OpenAI, base URL
   `https://openrouter.ai/api/v1` w ustawieniach zaawansowanych. Najlepiej osobny klucz z limitem.
2. Otwórz generację `llm` → **Add to → Playground → Fresh playground**.
3. **New split window**, inny model albo prompt, **Run All**.
4. **Save as prompt**, jeśli wynik jest lepszy.

---

## 5. Evals: LLM-as-a-judge, datasety, eksperymenty

**(a)** „Czy odpowiedzi wynikają z dokumentów?”, „czy nowy prompt nie zepsuł pytań o opłaty?”, „czy Gemini
Decisions odrzuca dobre fragmenty?”

**(b)** Dwa tryby ([pojęcia](https://langfuse.com/docs/evaluation/core-concepts)):
- **online** — ewaluator ocenia próbkę prawdziwego ruchu
  ([LLM-as-a-judge](https://langfuse.com/docs/evaluation/evaluation-methods/llm-as-a-judge)); zmienne
  `{{input}}`, `{{output}}` mapuje się z obserwacji; próbkowanie ustawia się w regule. Są też
  [ewaluatory kodowe](https://langfuse.com/docs/evaluation/evaluation-methods/code-evaluators) (Python/TS,
  bez sieci, 2 s).
- **offline** — [dataset](https://langfuse.com/docs/evaluation/experiments/datasets) i
  [eksperyment](https://langfuse.com/docs/evaluation/experiments/data-model), porównywane obok siebie.
  [Eksperyment z UI](https://langfuse.com/docs/evaluation/experiments/experiments-via-ui) testuje tylko
  prompt z modelem, nie cały lejek Raggera. Lejek testuje się
  [przez OTLP](https://langfuse.com/docs/evaluation/experiments/experiments-via-opentelemetry) — tak robi
  `ragger-bench`.

**U nas już jest:** dataset `golden-v1` (`ragger-bench sync`), eksperyment na każdy przebieg
`ragger-bench run`, porównanie lokalne `ragger-bench compare` i laboratorium konfiguracji.

**Czego brakuje:** ewaluatorów online, ocen przy eksperymentach (hit@k liczy się lokalnie i nie trafia jako
score), datasetu z rozmów, pełnego przebiegu golden (94 przypadki, uruchamia właściciel).

**„Czy Gemini Decisions odrzuca dobre fragmenty?”**
1. Ręcznie: otwórz trace → span `gemini_decisions` → Output ma każdy fragment z tekstem, `p_yes` i `kept`.
   Próg to 0,75. Model zwraca tylko liczbę, bez opisowego uzasadnienia.
2. Systematycznie: eksperyment golden z `decider=gemini_decisions` i z `decider=none`; porównaj hit@k na
   etapie decyzji. Jeśli dowód był w `rrf`, a zniknął po decyzji, to błąd filtra.
3. Online: ewaluator na spanie `gemini_decisions` z pytaniem „czy wśród odrzuconych jest fragment, który
   odpowiada?”. Kosztuje dodatkowe wywołanie modelu, więc na małej próbce.

**(c) Sędzia „czy odpowiedź wynika ze źródeł”**
1. Połączenie z modelem (sekcja 4).
2. **Evaluators → New evaluator → LLM-as-a-judge**; wynik Boolean albo Categorical.
3. Zakres: obserwacje o nazwie `llm`; mapuj `{{input}}` (fragmenty i pytanie są w wiadomościach) i `{{output}}`.
4. Przetestuj na próbce → **Create evaluator** → reguła z próbkowaniem 10%.
5. Po tygodniu przejrzyj 20 ocen ręcznie, zanim zaczniesz im ufać.

**(c) Dataset z produkcji:** obserwacja → **Add to → Dataset**, albo w tabeli zaznacz wiele i
**Actions → Add to dataset**.

---

## 6. Scores, annotation queues, feedback użytkownika

**(a)** „Które pytania kończą się 'Nie wiem'?”, „jaki odsetek odpowiedzi klienci oceniają źle?”, „czy ocena
człowieka zgadza się z sędzią?”

**(b)** Score to liczba, kategoria, tak/nie albo tekst przypięty do trace'u, obserwacji, sesji lub przebiegu
datasetu ([model](https://langfuse.com/docs/evaluation/scores/data-model)). Trzy drogi:
- **UI:** przycisk Annotate (wymaga wcześniej
  [score config](https://langfuse.com/faq/all/manage-score-configs));
- **API:** `POST /api/public/scores` z `traceId`, `name`, `value`, `dataType`, `comment`, `id`
  ([przez SDK/API](https://langfuse.com/docs/evaluation/evaluation-methods/scores-via-sdk));
- **ewaluator** (sekcja 5).

[Kolejka adnotacji](https://langfuse.com/docs/evaluation/evaluation-methods/annotation-queues) to lista
trace'ów do przejrzenia przez człowieka.

**U nas:** `trace_id` wraca w nagłówku `X-Trace-Id`, więc ocenę można przypiąć od razu. Odpowiedź „Nie
wiem” to `answer_outcome.metadata.abstain = true`. Kciuki w UI Raggera zapisują się tylko w przeglądarce
(`localStorage`). SimplyBot wysyła score `simulation_pass` z symulatora (stara droga `score-create`, nadal
przyjmowana, ale przypina się do trace'u, którego nie ma, dopóki tracing nie działa).

**Czego brakuje:** endpointu feedbacku (backend → `POST /scores`), score `abstain` i `degraded`, feedbacku z
bota („czy to pomogło?”).

**(c)**
1. **Project Settings → Scores → Create new score config**: np. `answer_quality` (dobra / częściowa / zła).
2. **New Queue** → wybierz config, nazwij „Nie wiem — przegląd”.
3. **Tracing** → filtr `name:answer_outcome metadata.abstain:true` → zaznacz → **Actions → Add to queue**.
4. W kolejce oceniaj i klikaj **Complete + next**. Złe przypadki dodaj do datasetu.

---

## 7. Dashboardy i metryki

**(a)** „Ile kosztuje dzień i rozmowa?”, „czy p95 mieści się w budżecie 2 s?”, „ile odpowiedzi jest
zdegradowanych?”

**(b)** [Własne dashboardy](https://langfuse.com/docs/metrics/features/custom-dashboards): do 5 zapytań i
formuł w widgecie; liczby, linie, słupki, top list, tabele. Można grupować po User id i Session id. **Po
kluczach metadata można filtrować, ale nie grupować**, a formuły nie mają histogramów. Dlatego rozkład P(tak)
i „udział Nie wiem według klasy pytania” wygodniej liczyć ze score'ów niż z metadata. Programowo:
[Metrics API v2](https://langfuse.com/docs/metrics/features/metrics-api) (`GET /api/public/v2/metrics`,
Hobby 100 zapytań dziennie).

**U nas:** koszt i tokeny wysyłamy; receptura widgetów jest w
[`langfuse-dashboard-qa15.md`](langfuse-dashboard-qa15.md) (nie sprawdzona w UI; widget z histogramem
P(tak) może się nie dać zbudować). Koszt przepisywania zapytań i dekompozycji widać w tokenach, ale bez
kwoty, jeśli dostawca jej nie zwróci.

**(c)**
1. **Dashboards → New dashboard → Add widget**.
2. „Ile kosztuje rozmowa”: tabela, Sum „Total cost”, Group by Session id. Średnia na rozmowę: formuła
   Sum(cost) / Uniq(session id). Obejmie to bota dopiero po naprawie jego tracingu i przekazaniu sesji.
3. Latencja: linia, p95 czasu, filtr `name` = `v1/search`, potem osobno `gemini_decisions`, `rerank`, `llm`.
4. „Nie wiem”: liczba z filtrem `name:answer_outcome metadata.abstain:true` podzielona przez liczbę
   `answer_outcome`.

---

## 8. Alerty, eksport, retencja

**(a)** „Dowiem się o skoku kosztu albo awarii, zanim zgłosi to klient.”

**(b)**
- [Alerty progowe](https://langfuse.com/docs/observability/features/alerts) na obserwacjach, score'ach i
  zużyciu; powiadomienia na Slack, PagerDuty, webhook albo GitHub Actions. Hobby: 2 alerty.
- [Spend alerts](https://langfuse.com/docs/administration/spend-alerts) dotyczą rachunku za Langfuse, nie
  kosztu modeli (od Core).
- Eksport [CSV/JSON z tabel](https://langfuse.com/docs/api-and-data-platform/features/export-from-ui);
  cykliczny do [S3/Blob](https://langfuse.com/docs/api-and-data-platform/features/export-to-blob-storage)
  tylko Enterprise albo Pro z dodatkiem.
- Odczyt [API](https://langfuse.com/docs/api-and-data-platform/features/public-api):
  `/api/public/v2/observations`, `/v2/metrics`, `/v3/scores`, `/experiments`.
- [Retencja](https://langfuse.com/docs/administration/data-retention) tylko Pro/Enterprise;
  [usuwanie trace'ów](https://langfuse.com/docs/administration/data-deletion) z UI i API na każdym planie
  (nie usuwa kopii w datasetach).

**(c)** **Alerts → New Alert**: (1) suma kosztu z 1 dnia powyżej progu; (2) p95 `v1/answer` powyżej np. 8 s.
Podłącz Slack w Automations (wymaga roli Admin/Owner). Eksport: tabela → filtr → przycisk eksportu →
**As CSV**, pobranie w Project Settings → Exports.

Pełna treść w śladach (D-138) jest zgodą na środowisko nieprodukcyjne. Przed danymi prawdziwych klientów
trzeba wrócić do redakcji, retencji i usuwania.

---

## Plan nauki (2 tygodnie, około 1 h dziennie)

| Dzień | Zadanie | Efekt |
|---|---|---|
| 1 | Smoke live Raggera; obejrzyj jeden trace od góry do dołu | wiesz, co gdzie jest |
| 2 | 10 własnych pytań; filtry po tagu i czasie | umiesz znaleźć konkretny przypadek |
| 3 | Sesja z `X-Session-Id` i kilkoma pytaniami | rozumiesz rozmowę jako sesję |
| 4 | Score config i ręczne oceny 10 odpowiedzi | pierwsze scores |
| 5 | Kolejka „Nie wiem” | lista realnych luk w korpusie |
| 6 | Połączenie z modelem, Playground na złym przypadku | umiesz eksperymentować |
| 7 | Prompt `answer_voice` w Langfuse, nowa wersja, rollback | rozumiesz etykiety |
| 8 | Dataset z 20 przypadków z dni 2–5 | własny zestaw testowy |
| 9 | Eksperyment promptu z UI na tym datasecie | porównanie wersji |
| 10 | Sędzia „wynika ze źródeł” na 10% | ocena online |
| 11 | Ręczna weryfikacja 20 ocen sędziego | wiesz, na ile mu ufać |
| 12 | Dashboard: koszt, latencja, „Nie wiem” | odpowiedzi na pytania biznesowe |
| 13 | Dwa alerty i eksport CSV | nadzór |
| 14 | Eksperyment `gemini_decisions` kontra `none` (smoke; pełny bench uruchamiasz sam) | decyzja o filtrze na danych |

## 5 najcenniejszych wdrożeń

| Priorytet | Co | Dlaczego | Gdzie |
|---|---|---|---|
| **P1** | Tracing SimplyBota przez OTLP | dziś najpewniej nie widać nic z bota | SimplyBot `bot_core/tracing.py` |
| **P1** | SimplyBot wysyła `X-Conversation-Id` i `X-Request-Id` do Raggera | jedna sesja: rozmowa + wyszukiwania; koszt rozmowy | SimplyBot `ragger_client.py` |
| **P1** | Scores: `abstain`, feedback 👍/👎, kolejka „Nie wiem” | zamienia logi w listę rzeczy do poprawy | Ragger (endpoint feedbacku), bot |
| **P1** | Sędzia online i dataset ze złych przypadków | mierzy, czy zmiany poprawiają odpowiedzi | konfiguracja w Langfuse |
| **P2** | Prompty w Langfuse z odświeżaniem cache, potem A/B; dashboard i 2 alerty | zmiany bez wdrożeń, nadzór kosztu | Ragger `prompt_loader.py`, UI |

Zanim cokolwiek z listy: smoke live, który potwierdzi uwierzytelnianie i to, jak atrybuty wyglądają w UI.

# Laboratorium w UI

[← Strona główna](index.md)

## Zakładka Search Simply

Ręczne testowanie `POST /v1/simplybot/search` (D-145/D-146/D-147), czyli wyszukiwania, którego używa SimplyBot.

| Pole | Domyślnie | Uwagi |
|---|---|---|
| Pytanie | puste | już przepisane; endpoint nie przepisuje go przez LLM |
| Grupy dokumentów | `simplybot` | identyfikatory po przecinku; grupy konta można zaznaczyć |
| `top_k` | 10 | jak `answer_max_docs` SimplyBota; 1–30 |
| Próg Gemini Decisions | 0,55 | wartość SimplyBota (`pipeline.decision_threshold`); można zmienić do testu |

Historii rozmowy i kanału nie ma: SimplyBot ich nie wysyła, a endpoint nie używa historii.
Pytania o opłaty SimplyBot może wyszukiwać z innym `top_k`, doklejać nazwę produktu i ponawiać wyszukiwanie;
zakładka wysyła jedno żądanie z tym, co wpisano. Redakcja danych osobowych też dzieje się po stronie SimplyBota.

Wynik: fragmenty (tytuł, strona, sekcja, score, p_yes, treść), `trace_id` z linkiem do Langfuse,
`query_class`/`abstain`/`degraded` i czasy etapów. Embedding + kNN i BM25 biegną równolegle,
więc ich czasów nie należy sumować. `timings_ms.embedding`, `knn` i `bm25` są zwracane tylko z `debug=true`.
Rerank pominięty, bo kandydatów po filtrze jest mniej niż `top_k` (D-147), jest opisany wprost.

„Porównaj z /v1/search” wysyła to samo żądanie do obu endpointów (dwa płatne wywołania).

Dostęp jak w innych zakładkach: sesja (cookie) i ACL grup; klucz API nie trafia do przeglądarki.
Grupa spoza uprawnień daje błąd 403.

## Laboratorium · chunk × top_k

Opis: [Experiments lab](eval/experiments-lab.md).

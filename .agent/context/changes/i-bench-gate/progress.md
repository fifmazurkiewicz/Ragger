# Faza I
In progress. Czysty worktree, gałąź z origin/main. Plan: stałe 20 ID, lokalny indeks FTS5 na zapisanym wycinku stron, matcher QA-05; raport różnic manifestów i walidacja cytatu po odświeżeniu ekstrakcji; próbny run na oddzielnym fake HTTP. Pełny QA-22 wykonuje właściciel.
Ryzyka wg docs/testing-strategy.md: fałszywy PASS przy częściowym recall (średni wpływ / średnie prawdopodobieństwo, QA-17); pominięcie usuniętej lub zmienionej strony (średni/średnie, QA-19); interpretacja zapytania jako składni FTS (średni/niskie, wejście golden). Sprawdzić syntetycznie, w CI 20 ID, lokalnie jeden smoke.

Smoke PASS: jedno pytanie z golden-v1 przez CLI i izolowany fake HTTP, hit@5 RRF 1, oceniono 1, unmapped 0; koszt 0 USD. Test QA-19 objął usunięcie, zmianę cytatu i brak nowej ekstrakcji. QA-22 pełny pozostaje Blocked dla właściciela. QA-17: progi robocze do akceptacji po CI.

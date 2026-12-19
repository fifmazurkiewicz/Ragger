# Plan RG-qa10-langfuse-live

## Zakres i kryteria akceptacji

1. Jedno polecenie wykonuje idempotentny sync, jeden przypadek smoke i
   automatyczne porównanie z baseline QA-08.
2. Ponowienie nie tworzy drugiego elementu datasetu dla tego samego case'a.
3. Częściowe/brakujące poświadczenia zatrzymują pracę przed ingestem.
4. Wynik live jest widoczny jako eksperyment Langfuse i ma ten sam case co
   baseline; porównanie kończy się PASS albo jawną regresją.
5. Instrukcja używa własnych portów i nie ujawnia sekretów.

## Etapy automatyczne

1. Dodać launcher i recepturę operatora.
2. Uzupełnić testy powtarzalności i bezpiecznego preflightu.
3. Uruchomić testy, lint i typy pakietu `bench`.
4. Na własnym stosie wykonać live smoke z limitem jednego przypadku, potem
   powtórzyć sync i potwierdzić brak duplikatu.
5. Przegląd implementacji, commit, push, PR i kontrola CI.

## Mapa ryzyk zmiany

| Scenariusz | Wpływ | Prawdop. | Głębokość i źródło |
|---|---|---|---|
| Powtórzenie tworzy duplikat case'a i porównania liczą inne dane | średni | średnie | test behawioralny stabilnego UUID + dwa sync na fake HTTP; QA-10, karta |
| Brak jednego klucza uruchamia ingest albo wysyła dane do złego projektu | wysoki | niskie | test preflight bez żądań; QA-24, AGENTS.md |
| Smoke porównuje inny case, golden lub `top_k` | średni | średnie | istniejące testy `compare` + obowiązkowa bramka w launcherze; QA-08 |
| Sekret trafia do argv, raportu lub logu | wysoki | niskie | `--api-key-env`, `uv --env-file`, istniejące testy secret leak; QA-24 |
| Agent zużywa koszt pełnego benchmarku | średni | niskie | dokładnie jeden case, brak `/answer`, limit D-125; D-125 |

Oceny pochodzą z potwierdzonej `docs/testing-strategy.md`; nie obniżają jej
istniejącej głębokości.

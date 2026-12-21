# Plan

## Ryzyka zmiany

| Scenariusz | Wpływ | Prawdop. | Test |
|---|---|---|---|
| Klucz bez `groups` zarządza grupami | wysoki | średnie | behawioralny API: 403 |
| Klucz widzi lub usuwa cudzą grupę | wysoki | średnie | abuse API: brak na liście, DELETE 404 |
| Usunięta grupa pozostawia dokumenty/chunki lub wyniki search | wysoki | średnie | integracyjny API + prawdziwy Qdrant |
| Przekroczenie limitu tworzy dalsze grupy | średni | średnie | test granicy limitu |
| Admin i klucz używają różnych kaskad | wysoki | niski | testy obu tras przez wspólną usługę |

Oceny nie obniżają głębokości potwierdzonej mapy `docs/testing-strategy.md`.
Wymagania i scenariusze podał właściciel 2026-12-21.

## Etapy

1. Rozszerzyć scope, usługę grup i audyt.
2. Dodać publiczny router i admin DELETE ze wspólną kaskadą.
3. Uzupełnić kontrakty, changelog, ACL, decyzję i diagram.
4. Uruchomić ruff, mypy, pytest oraz test Qdrant na porcie 26340.
5. Implementation review, commit, push i PR.

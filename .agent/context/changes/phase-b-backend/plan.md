# Faza B backend — PR #12

Źródło: zatwierdzony ~/dev/fazy_simplybot_ragger_search.md, bieżące polecenie właściciela, D-12/D-115/D-116. Natywna implementacja istniejącego PR; bez Admin UI, bez merge main i bez nowych zależności. Merge origin/main zachowuje historię bez force push.

1. Rozwiązać konflikty i utrzymać migrację starej bazy.
2. Minimalna trwała aplikacja→grupy: tabela applications (app_name PK) i application_groups, migracja istniejących nazw i przypisań z kluczy. Klucz zachowuje swój grant; efektywny dostęp = przecięcie przypisania aplikacji i klucza (zmiana app nigdy nie rozszerzy istniejącego klucza). CLI app create/list/set-groups, group create --slug simplybot (group_id=slug), key create dla aplikacji z ograniczonymi grupami/read. Istniejące create_key tworzy brakującą app w tej samej transakcji.
3. /search wymaga Authorization Bearer i read; brak/zły/odwołany =401, brak scope=403, limity=429+Retry-After, brak skonfigurowanej usługi=503. Bez fallback local ani principal z body. Service tylko z backendowego pepper; brak pepper nie blokuje ingestu. Żadnego tworzenia realnego klucza w zadaniu.
4. Adapter principal do Qdrant z owner_id=None dla kluczy (bez dostępu owner-only/local); scope może jedynie zawężać. Obca grupa=403 i strukturalny log D-115.
5. OpenAPI search Bearer + odpowiedzi 401/403/429/503; test kontraktowy runtime vs YAML.
6. Dokumentacja CLI, progress, roadmap, diagram przepływu; niezależny review i zielony CI na PR #12.

## Ryzyka i weryfikacja

Źródła: docs/testing-strategy.md ACL/sekrety, D-115, AUTH-06 risk map z r3-api-keys/progress.md.
- Cudze dokumenty dla klucza (wysoki wpływ/średnie prawdopodobieństwo): integracja API z prawdziwym Qdrant JSON/SSE, obca i owner-only grupa, zawężenie i 403.
- Bypass Bearer, principal w body, klucz bez read (wysoki/średnie): test API, brak legacy nagłówka, brak konfiguracji, nieznany/odwołany/rotacja, 429 i Retry-After.
- Utrata przypisań po migracji/zmianie app (wysoki/niskie): migracja v2 z istniejącym kluczem, trwałość, zmiana grup w nowym połączeniu.
- Klucz/pepper/query w logach (wysoki/niskie): syntetyczne wartości, DB/list/HTTP/security logs; istniejące QA-24 rozszerzone o pepper.
- CLI seed błędny ACL slug (średni/średnie): grupa simplybot ID exact, app SimplyBot, scope read; ponowny odczyt z SQLite, brak sekretu na listach.

TDD: najpierw regresje RED, potem minimalny kod i GREEN; auth i ACL nie mockowane, zewnętrzny embedding HTTP fake, Qdrant realny w integracji. Testy frontendu tylko istniejące CI; poprawić odziedziczone formatowanie bez zmian UI.

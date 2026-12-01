# Weryfikacja F1

| Test | Zachowanie | Zmiana wykrywana przez test |
|---|---|---|
| test_catalog_targets_isolate_personal_and_group_documents | Każdy z dwóch członków widzi własny katalog prywatny i dokumenty swoich grup, również przy filtrowaniu kosza | Pominięcie tożsamości sesji albo filtra miejsca |
| test_catalog_key_has_only_its_group_target | Klucz ma pusty katalog prywatny i widzi przypisaną grupę | Udostępnienie dokumentów grupowych w prywatnym katalogu klucza |
| test_local_catalog_targets_distinguish_private_and_group | Starsze lokalne rekordy bez grup trafiają do prywatnego katalogu, przypisane grupie do grupowego | Zaliczenie obu rekordów do tego samego widoku |
| test_catalog_rejects_unknown_target | Nieznany target daje 422 | Zignorowanie nieznanej wartości i zwrócenie wyników |

Cztery nowe testy nie przeszły na bazie `5af67d9`. Po zmianie wszystkie 24
testy katalogu, uwierzytelnienia ingestu i kosza przeszły. Celowe pominięcie
parametru w izolowanym procesie ponownie zatrzymało test izolacji sesji.

Pełny lokalny pytest backendu dał 618 zaliczonych i 33 pominięte. Ruff, kontrola
formatowania, mypy i budowa paczki przeszły. W obu wersjach OpenAPI sprawdzono
opcjonalność parametru, listę wartości i odpowiedź 422. W izolowanej kopii
połączonej z uploadem `8bc2998` przeszło 17 testów katalogu, w tym test sesji
z prywatnymi plikami utworzonymi przez rzeczywisty POST z `target=owner`.

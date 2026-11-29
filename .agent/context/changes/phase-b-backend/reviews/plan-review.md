# Plan review

APPROVE. Bieżący owner plan autoryzuje backend B; obecny kod ma keys/limity/CLI, lecz dependency nie jest zamontowane, Search przyjmuje hardcoded local, a Qdrant wymaga owner_id. To udokumentowane przyczyny braku izolacji aplikacji. Minimalny adapter owner_id=None i obowiązkowy Bearer usuwa bypass bez fikcyjnego ownera. Efektywne grupy są przecięciem grantów, scope tylko zawęża.

Każde kryterium ma regresję API/SQLite/CLI/kontrakt; wysokie ryzyko ACL weryfikowane na realnym Qdrant. Konfiguracja i prawdziwe klucze pozostają manualne; testy syntetyczne. Brak Admin UI i endpointów admin w tym backendowym wycinku (CLI stanowi interfejs zarządzania). Bez zmiany deploymentu.

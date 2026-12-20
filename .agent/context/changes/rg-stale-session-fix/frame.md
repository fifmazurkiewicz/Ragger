# RG-stale-session-fix — problem

Nieaktualne cookie `ragger_session` blokuje lokalny fallback Bearer w proxy Vite.
Użytkownik widzi techniczne `invalid_api_key`, mimo że skonfigurowany klucz developerski
jest prawidłowy.

Kryteria akceptacji:

- backend kasuje nieaktualne cookie przy 401;
- prawidłowy Bearer ma pierwszeństwo przed nieaktualnym cookie;
- frontend czyści stan sesji i ponawia żądanie dokładnie raz;
- błędy rozróżniają wygasłą sesję od nieprawidłowego klucza API;
- ekran Rozmowy nie pokazuje wewnętrznych identyfikatorów jako głównych etykiet.

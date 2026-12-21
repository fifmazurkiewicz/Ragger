# Decisions

- Scope nazywa się `groups` (najmniejsze uprawnienie, bez niejednoznacznego `manage`).
- Limit wynosi 100 grup na klucz; przekroczenie zwraca 409 `group_limit_exceeded`.
- Cudza/nieistniejąca grupa w publicznym DELETE zwraca 404 `group_not_found`.
- Usunięcie grupy trwale usuwa każdy dokument przypisany do tej grupy oraz jego
  chunki, po czym usuwa przypisania grupy. Operacja jest audytowana bez treści.
- PATCH nazwy pozostaje poza zakresem jako opcjonalny.

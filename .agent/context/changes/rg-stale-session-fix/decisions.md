# Decyzje

1. Nieaktualna sesja dostaje publiczny kod `invalid_session`, nagłówek
   `X-Ragger-Session-Invalid: 1` i kasujące `Set-Cookie`. Dzięki temu klient nie
   musi zgadywać na podstawie ogólnego 401.
2. Bearer pozostaje źródłem tożsamości, gdy jest obecny; stare cookie nie może go
   przesłonić.
3. `httpFetch` ponawia tylko odpowiedź 401 z nagłówkiem nieaktualnej sesji i tylko
   raz. Gdy ponowienie także zwróci 401, zachowuje pierwotną odpowiedź, aby UI
   pokazał przyczynę sesyjną. Inne wyniki ponowienia są zwracane bez zmian.
4. Stan logowania jest zerowany przez zdarzenie aplikacyjne emitowane przez wspólny
   wrapper HTTP, bez wiązania klienta API z hookiem Reacta.
5. Cookie równe `admin_session_secret` tworzy osobny principal `admin` z read/write
   i pełnym dostępem bez ACL. Nie jest utożsamiane z kontem użytkownika o roli admin,
   które nadal podlega członkostwom.
6. `/v1/auth/me` raportuje developerską sesję admina jako `access: "full"`, aby
   istniejący frontendowy model sesji mógł pokazać jej zakres bez nowego endpointu.

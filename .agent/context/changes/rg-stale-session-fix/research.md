# Research

- `backend/src/ragger/auth/deps.py` wybiera sesję tylko bez Bearera, ale nie kasuje
  cookie, gdy token sesji nie istnieje w `UserStore`.
- `frontend/vite/proxyBearer.ts` celowo nie dokleja developerskiego Bearera, gdy
  nagłówek Cookie zawiera `ragger_session`.
- `frontend/src/api/http.ts` jest wspólnym wrapperem żądań same-origin i nadaje się
  do jednorazowego odzyskania po wygasłej sesji.
- `useAuthSession` jest źródłem stanu zalogowania; może reagować na wspólne zdarzenie
  wygaśnięcia sesji.
- Graft był niedostępny: `npx ... graft check` zakończył się `Permission denied` po
  wcześniejszym błędzie sieci sandboxa. Użyto ukierunkowanego `rg` i dokumentacji.

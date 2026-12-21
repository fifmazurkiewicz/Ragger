# Plan

## Ryzyka zmiany

| Scenariusz | Wpływ | Prawdopodobieństwo | Wymagana weryfikacja | Źródło |
|---|---|---|---|---|
| Stare cookie nadal blokuje dostęp do rozmów mimo poprawnego Bearera | średni | wysokie | behawioralny test API z cookie + Bearer | zgłoszenie RG-stale-session-fix |
| Stare cookie bez Bearera nie jest usuwane i powoduje pętlę 401 | średni | wysokie | behawioralny test API oraz test jednego ponowienia UI | zgłoszenie RG-stale-session-fix |
| Nieprawidłowy Bearer zostaje błędnie zaakceptowany przez obecność cookie | wysoki | niski | istniejące testy auth + przypadek negatywny | `docs/testing-strategy.md`, kontrakt auth |
| UI nadal pokazuje techniczne kody lub oznaczenia wewnętrzne | niski | wysokie | test renderowania komunikatów i etykiet | zgłoszenie RG-stale-session-fix |
| Ważne cookie developerskiego admina zostaje skasowane lub ograniczone ACL | wysoki | wysokie | behawioralne API Search/Rozmowy + jednostkowy filtr Qdrant + UI sesji | uzupełnienie do PR #270 |

Oceny nie obniżają głębokości istniejącej mapy ryzyka; przypadek nadużycia obejmuje
odrzucenie nieprawidłowego Bearera.

## Etapy

1. Dodać kontrakt wygasłej sesji i fallback Bearer w backendzie.
2. Dodać jednorazowe odzyskanie oraz synchronizację stanu sesji we frontendzie.
3. Uprościć komunikaty i etykiety Rozmów.
4. Uruchomić testy celowane, lint/typecheck/build, przegląd implementacji i CI PR-a.
5. Rozpoznać developerską sesję admina jako pełny dostęp i nie kasować jej cookie.

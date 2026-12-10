# fix: Gemini decisions „pominięty” — diagnoza i widoczność powodu

## Diagnoza na żywo (2026-12-10, własny skrypt, payload jak `_decide`, bez czytania .env)
- `google/gemini-decision-1`, 2 pytania: pierwsze wywołanie **HTTP 429** (`Rate limit exceeded for model gemini-decision-1 … Please retry in 5s`, upstream Google AI Studio, błąd 0,36 s). Ponowienie po 7 s: **200**, `noul` liczbowe, `output_tokens: 0` (brak `reasoning_tokens`), kształt `answers` poprawny (dodatkowe pole `confidence` jest nieszkodliwe).
- Realistyczny obciążony przypadek (2 równoległe partie 16+14 pytań z chunkami 1500 zn., 6 powtórzeń): wszystkie 200, 0,3–0,7 s; `liquid/d1.2` i `cloudflare/clef-flash`: 200. Klasa `OpenRouterDrexNoul` z modelem Gemini na 30 kandydatach: nie pominięta, 0,46 s, 0,00036 USD. Drex Max: 200, 1,9 s.
- Wniosek: poprawny payload/typ `noul`/reasoning/kształt odpowiedzi **nie** są przyczyną; jedyna zaobserwowana porażka to upstreamowy **429** (limit modelu Gemini, okno ~5 s dłuższe niż budżet 5 s — retry nie pomoże). Problemu „przy każdym zapytaniu” nie udało się odtworzyć; powód ma teraz być widoczny przy następnym wystąpieniu.

## Zmiany
- `DrexUnavailable.reason`: `no_api_key`, `http_<status>`, `timeout`, `network`, `invalid_json`, `reasoning_tokens`, `bad_answer`, `cost_budget`; WARNING `decision_unavailable model=… reason=…` (bez treści dostawcy/zapytania); `filter_with_drex` przenosi powód do `skip_reason`.
- `StageEvent.reason` = opis PL (`describe_skip_reason`), `trace.decision_skip_reason` = kod; UI: dopisek w banerze „Tryb awaryjny rankingu” („Gemini decisions pominięty: limit zapytań dostawcy (HTTP 429)”).
- Reguła reasoning_tokens bez zmian (odrzuca), teraz z nazwanym powodem; Gemini nie raportuje reasoning_tokens.

## Koszt
≈ 0,01 USD (kilkadziesiąt wywołań po ułamki centa; ≤ 0,05 USD).

## Decyzja właściciela 2026-12-10: miękki budżet etapu decyzji (D-128)
- 5 s = budżet miękki dla Drex Max i Gemini decisions (flaga `soft_budget_exceeded`, wynik używany); twardy limit 15 s (`DECISION_HARD_LIMIT_S`) → pominięcie `timeout`.
- 429 z podpowiedzią (Retry-After / „retry in Ns”, ≤ 30 s): odczekaj i ponów raz, jeśli mieści się w twardym limicie; inaczej `http_429`. Stan ponowienia przez ContextVar (współbieżne partie, brak zmiany sygnatur).
- UI: notatka w wierszu etapu („przekroczono miękki budżet 5 s; limit dostawcy, ponowiono po 5 s”).
- Testy: 7 s→użyty+flaga, 429→200, 429→429, 429 bez podpowiedzi, podpowiedź poza limitem, >15 s→timeout, event stage z flagami; frontend: wiersz z flagą.
- Wpływ: wolny dostawca wydłuża zapytanie do 15 s zamiast cichej degradacji; SimplyBot (budżet 2 s miękki, SEARCH_BUDGET_MS) widzi to jako przekroczenie budżetu.

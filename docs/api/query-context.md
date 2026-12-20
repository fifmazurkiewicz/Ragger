# Pytania uzupełniające i przepisywanie zapytania (RG-QUERY-CONTEXT)

Stan na `main` + część zrobiona w tej karcie. Kontrakt `/v1` bez zmian (reguły: `versioning.md`).

## Kontrakt historii i kontekstu

| Element | Zasada |
|---|---|
| `history` (`/v1/search`, `/v1/answer`) | do 5 tur `{role: user\|assistant, content ≤ 4000}`; **ostatnie pytanie** jest w `query`, nie w `history`. |
| `conversation_id` (`/v1/answer`) | zamiast `history`: serwer dostarcza historię; podanie obu = 422 `invalid_request`. Cudza lub nieznana rozmowa = 404 `conversation_not_found`. |
| Przepisanie | **raz, w Raggerze**: gdy jest historia, jedno wywołanie LLM zwraca samodzielne zapytanie; `/v1/answer` przekazuje już przepisane zapytanie do wyszukiwania i nie przepisuje go drugi raz. Klient (SimplyBot) nie musi przepisywać. |
| `rewritten_query` | pole odpowiedzi: zapytanie faktycznie użyte do wyszukiwania po przepisaniu LLM (`null`, gdy użyto oryginału). Klient może je pokazać lub zalogować; nie jest to nowa treść do odpowiedzi użytkownikowi. |
| Budżet | miękki 1,5 s dla przepisywania (przekroczenie tylko flaguje); timeout/błąd modelu = zapytanie bez przepisania, bez błędu dla klienta. |

## Ochrona nazw własnych produktów

Normalizacja liczebników (słowa → cyfry) **nie rusza nazw produktów** zawierających liczebnik:
„Konto za Zero” zostaje „Konto za Zero” (także w odmianie: „w Koncie za Zero”, „kontem za zero”), a „opłata zero złotych”
nadal daje „opłata 0 zł”. Dotyczy trzech miejsc:

1. normalizacja deterministyczna (`query_text.normalize_query`) — nazwa jest maskowana na czas konwersji;
2. wejście do przepisywania LLM dostaje tekst z nienaruszoną nazwą, a prompty (`query_normalize`, `query_rewrite`)
   zabraniają zmiany nazw własnych;
3. strażnik po odpowiedzi modelu (`restore_protected`): jeśli model mimo to zapisał „konto za 0”, wraca pisownia z pytania
   użytkownika.

Lista chronionych nazw: `PROTECTED_NAMES` w `backend/src/ragger/query_text.py` (para: wzorzec nazwy i jej forma z cyfrą).
Nowy produkt z liczebnikiem w nazwie = nowa para + test w `tests/test_query_text.py`.

## Nie zrobione w tej karcie (do ustalenia)

- Przekazywanie przez klienta własnej listy chronionych nazw w żądaniu (`protected_terms`, zmiana addytywna `/v1`) —
  dziś lista jest stała w Raggerze; katalog produktów należy do SimplyBota.
- Jawne pole odpowiedzi „powód przepisania” poza istniejącym `trace.query_rewrite` (tylko `debug=true`).

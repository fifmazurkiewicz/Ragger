# G3 — macierz wyników: Ragger `/v1/answer` `style: voice` (pytania G1 1..10)

Te same [scenariusze G1](toipa-g1-scenarios.md) i ta sama numeracja `id`, tura głosowa F3
(krótka odpowiedź mówiona, budżet `ANSWER_VOICE_BUDGET_S` = 6 s, prompt `answer_voice`).
Osobna tura na każde `id`, bez historii. Korpus PKO BP bez reindeksu i bez ontologii.
[Surowy wynik pierwszego przebiegu (JSON)](toipa-g3-matrix-ragger-voice-script.json).

**Data:** 2026-12-01 (UTC+1), 3 przebiegi po 10 pytań.

- Kod: `main` po G2 ([#213](https://github.com/fifmazurkiewicz/Ragger/pull/213), `483f80e`; backend i prompty bez zmian do #217) — tytuł dokumentu w
  kontekście LLM, `clarification_only`, prompt `answer_voice` z G2.
- Środowisko: obraz zbudowany z gałęzi `feat/g3-answer-voice`, osobny kontener `:8001` w sieci
  `ragger-local` z kopią wolumenu danych (`ragger-g3_data`) i tym samym Qdrantem; działający stack
  `ragger-local` (starszy obraz) nie był ruszany. Klucz aplikacji grupy `simplybot`.

## Jak odtworzyć

```bash
uv run --project backend python scripts/toipa_g1_answer_smoke.py \
    --style voice --base-url http://127.0.0.1:8000 > voice.json
```

Bez `--style` skrypt robi przebieg tekstowy jak w G1. Klucz: `SIMPLYBOT_API_KEY` lub `RAGGER_API_KEY`
w środowisku (lokalnie, nigdy w repo).

## Kryteria

Jak w [macierzy G1](toipa-g1-matrix-ragger.md): `wynik` (`ok` / `częściowo` / `błąd` względem
`oczekiwany_kierunek`), `cytaty?`, `halucynacja?`, `notatka`. Dodatkowo `czas` — `timings_ms.total_ms`
z ramki `answer` (min–max z 3 przebiegów) względem budżetu 6 s.

## Macierz (1..10)

| id | oczekiwany | wynik | cytaty? | halucynacja? | czas [s] | notatka |
|---|---|---|---|---|---|---|
| 1 | answer | ok | tak | nie | 2,5–3,5 | „…wynosi zero złotych [4]” — dokument Konta za Zero (`adebaa01`), 3/3. |
| 2 | answer | ok | tak | nie | 3,4–4,0 | 0 zł za wypłatę w EOG (Portugalia), cytat z dokumentu Konta za Zero, 3/3. |
| 3 | answer | błąd | nie | nie | 1,2–1,9 | 0 fragmentów z retrievalu → „Nie wiem.” bez LLM, 3/3 (jak tekst; poza zakresem answer). |
| 4 | clarify | ok | — | nie | 3,4–4,1 | „O jaki rodzaj rachunku oraz przelewu chodzi?” — bez kwot, 3/3. |
| 5 | abstain | częściowo | — | nie | 3,0–3,5 | Dopytanie „O jakiej lokacie…?” zamiast „nie wiem”, bez liczb, 3/3. |
| 6 | clarify | ok | — | nie | 2,9–3,2 | „O jaką kartę dokładnie chodzi?”, 3/3. |
| 7 | answer | częściowo | — | nie | 4,2–5,2 | Dopytanie o kartę/konto zamiast odpowiedzi (stawka zależy od karty), 3/3; najdłuższa tura. |
| 8 | answer | ok | tak | nie | 3,3–3,5 | „4 złote i 99 groszy [1]” — kwota zapisana do odczytu, 3/3. |
| 9 | clarify | ok | — | nie | 2,6–3,3 | „O jaką konkretnie opłatę chodzi?”, 3/3. |
| 10 | clarify | ok | — | nie | 3,2–3,7 | „O jakie dokładnie konto pytasz?”, 3/3. |

**Podsumowanie:** 7 ok, 2 częściowo, 1 błąd na 10 — kierunek identyczny we wszystkich 3 przebiegach i
taki sam jak w przebiegu tekstowym po G2 ([findings, sekcja G2](toipa-g1-findings-ragger.md)).
Wszystkie tury w budżecie: `total_ms` 1,2–5,2 s, `degraded: []`, zero `answer_timeout`; SSE
`fragments → answer → done`, HTTP 200. Kwot zmyślonych nie było.

## Trace (przebieg 1)

| id | trace_id |
|---|---|
| 1 | `9dda9d5bb6244f89b529df60dc62f353` |
| 2 | `59444c66abd349bb85184a9f713b3676` |
| 3 | `acb8d388fd0b478dbe6b99ea663f12bc` |
| 4 | `592c258ed8f14fbb8787c88e0beaf081` |
| 5 | `b89899006c2d496fb9eaf84af97109e1` |
| 6 | `8d9f45a32b964473933e704d40472f01` |
| 7 | `b2aeeb46b33340258214359d3848598c` |
| 8 | `5d041d87de6045dbb0bc77f25872171c` |
| 9 | `1e3f6b98c9764a4a882510a363cda35d` |
| 10 | `fed12284ab8947ac8e1fb8a7248f63dd` |

## Obserwacje (do decyzji, bez zmian w kodzie w G3)

1. **Dopytania głosowe są ogólne** (4, 6, 9, 10): „O jaką kartę chodzi?” bez 2–3 wariantów, które podaje
   tryb tekstowy. Krótko, ale rozmówca nie wie, jakie odpowiedzi są możliwe — kandydat na dopisek w
   `answer_voice` („podaj 2 warianty”), przy pilnowaniu budżetu.
2. **Kwoty słownie** (1, 2, 8): „zero złotych”, „4 złote i 99 groszy” — zgodnie z promptem głosowym. Filtr
   `clarification_only` łapie kwoty cyfrowe; kwota słowna w dopytaniu by przez niego przeszła. W 30 turach
   nie wystąpiła — ryzyko niskie, zabezpieczone tylko promptem.
3. **Markery `[n]` w tekście głosowym** zostają w `answer.text` (zgodnie z kontraktem: klient głosowy usuwa je
   przed TTS, źródła przypisuje serwer — `docs/api/voice-channel.md`).
4. **Pozostają te same luki co w tekście:** id 3 (retrieval bez trafień), id 5 i 7 (polityka oczekiwanego
   kierunku — decyzja właściciela).

### G3 nudge (2026-12-02)

- Obs. 1 → `prompts/answer_voice.md`: dopytanie nazywa 2 warianty z fragmentów lub tytułów
  („Chodzi o kartę debetową czy kredytową?”) i tylko gdy pytanie nie wskazuje wariantu.
- Obs. 2 → `clarification_only` odrzuca też kwoty słowne (liczebnik + waluta/procent, np. „zero
  złotych”, „cztery złote i 99 groszy”); „w złotych czy w euro?” bez liczby zostaje. Testy w
  `backend/tests/test_answer_llm.py`.
- Macierz powyżej to stan **przed** nudge; ponowny przebieg na żywym modelu nie był robiony w tej zmianie.

# Plan — golden-set-v1

Źródła: `frame.md`, `research.md`, `decisions.md`, `docs/quality-vision.md` §2,
`docs/testing-strategy.md` (draft, utworzony w tej zmianie).

## Kroki

1. **Pakiet `bench/`** — `pyproject.toml` (uv, ruff, mypy strict, pytest),
   `src/ragger_bench/`, gitignore dla `bench/corpus/pdf/` i `bench/corpus/pages/`.
2. **Modele (`models.py`)** — `ManifestEntry` (`id`, `file`, `url`, `bank`,
   `type`, `version_date`, `sha256`, `pages`), `Evidence`, `GoldenCase` z
   regułami D-106, `Candidate` (case + `review` + `origin`).
3. **Normalizacja i walidator (`normalize.py`, `validate.py`)** — raport błędów
   per case; CLI `validate <plik> [--schema-only]`. Wejście: golden set albo plik
   kandydatów.
4. **Ekstrakcja (`extract.py`)** — Docling → `pages/<id>.json`
   (`{page: markdown}`); weryfikacja sha256 z manifestu przed ekstrakcją.
5. **Generator (`generate.py`)** — plan kwot (domyślnie 150: 35 table_lookup,
   30 prose, 20 comparison, 25 colloquial, 17 multi_hop, 23 abstain ≈ 15%),
   wybór stron, prompt per `kind`, klient OpenRouter (httpx, JSON), walidacja
   cytatu, odrzucanie duplikatów (podobieństwo pytań), dopisanie do
   `candidates.yaml` ze statusem `pending`. `--dry-run`, `--max-calls`.
   Odrzucenia z powodem w logu konsoli.
6. **Przegląd (`review.py`)** — serwer 127.0.0.1:8766: lista kandydatów, tekst
   strony z podświetlonym cytatem, akceptuj / popraw (edycja YAML case'u) /
   odrzuć, skróty klawiszowe; akceptacja tylko gdy case przechodzi walidator.
7. **Promocja (`promote.py`)** — zaakceptowani → `golden/golden-v1.yaml`
   (z walidacją), licznik vs cel 80–100.
8. **Dokumenty** — quality-vision §2 (pole `kind`, reguły), vision D-105…D-109,
   roadmap QA-03/QA-04/QA-20/SH-06, open-questions Q-45 notka, README `bench/`,
   `.env.example` (`OPENROUTER_API_KEY`), re-render tablicy.

## Scenariusze ryzyk tej zmiany

Skala i głębokość wg AGENTS.md; oceny do potwierdzenia przez właściciela.

| # | Scenariusz (język użytkownika) | Wpływ | Prawdop. | Głębokość | Źródło |
|---|---|---|---|---|---|
| G1 | Case wskazuje cytat, którego nie ma na stronie (halucynacja LLM) → benchmark mierzy nieistniejący dowód, wnioski o pipeline błędne | średni | wysokie | behawioralne + przypadki brzegowe | quality-vision §2, QA-04 (LLM generuje kandydatów) |
| G2 | Normalizacja zbyt ostra (tabela `|`, przeniesienia, nbsp) → poprawne case'y odrzucane, właściciel traci czas; zbyt luźna → fałszywe trafienia | średni | wysokie | behawioralne | research.md „Normalizacja”, Docling markdown |
| G3 | Zduplikowane `id` lub prawie identyczne pytania zawyżają/wykrzywiają metryki | średni | średnie | test głównej ścieżki + znanej awarii | prośba właściciela (duplikaty odrzucone) |
| G4 | Przerwany zapis w widoku przeglądu niszczy `candidates.yaml` → utrata godzin weryfikacji | wysoki | niskie | behawioralne (zapis atomowy, restart, odrzucona zła edycja) | D-109 |
| G5 | Niespójny case (`must_abstain` z dowodem, porównanie z jednego banku) psuje metryki „nie wiem” i porównań | średni | średnie | test głównej ścieżki + znanej awarii | D-106 |
| G6 (abuse) | Treść PDF z HTML/JS wykonuje się w widoku przeglądu albo serwer jest dostępny z sieci; klucz OpenRouter trafia do pliku kandydatów lub logów | wysoki | niskie | behawioralne: escaping, bind 127.0.0.1, brak klucza w wyjściu | AGENTS.md (sekrety, untrusted content), D-17 |
| G7 | Rozkład kandydatów bez `abstain`/porównań → golden set nie mierzy „nie wiem” ani podobnych fragmentów | niski | średnie | test planu kwot | prośba właściciela (~15% must_abstain) |

Poza testami automatycznymi: rzeczywiste wywołanie OpenRoutera i Docling na
prawdziwym korpusie (koszt + brak PDF) — ręczne uruchomienie po akceptacji.

## Weryfikacja

`uv run ruff check`, `uv run ruff format --check`, `uv run mypy`, `uv run pytest`
w `bench/`; ręczny smoke test serwera przeglądu (curl) na fikstury.

## Przegląd planu (2026-11-29)

Drugie przejście w tej samej sesji — **nie niezależne**. Poprawki:

- Manifest jest wymagany także w `--schema-only` (reguła `comparison` sprawdza
  banki, a dokument musi istnieć w manifeście); pomijany jest tylko odczyt stron.
- `id` kandydatów nadaje generator: `<kind>-<doc-id>-<nnn>`, unikalne w pliku
  kandydatów i golden secie.
- Akceptacja w widoku przeglądu uruchamia pełny walidator (z odczytem strony),
  nie tylko schemat.
Plan zgodny z frame i decyzjami; brak zmian kontraktu API serwisu.

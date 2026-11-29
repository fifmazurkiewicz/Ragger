# ragger-bench — golden set

Golden v1 = tylko PKO BP (D-98): bez pytań porównawczych, dopóki nie dojdzie drugi bank.

Samodzielny pakiet (uv, Python 3.12) do budowy i walidacji golden setu Raggera
(QA-03, QA-04). Format case'u: `docs/quality-vision.md` §2; decyzje D-105–D-109.

```bash
cd bench
uv sync --locked                          # + `--extra extract` dla Doclinga (ciężki: torch)
uv run ragger-bench import ../dane/PKOBP/manifest.yaml --bank-id pko   # jeden manifest na bank: dane/<Bank>/
uv run ragger-bench extract               # Docling → corpus/pages/<doc>.json (sprawdza sha256)
uv run ragger-bench generate --dry-run    # plan kwot + szacunek kosztu, bez wywołań (dziś ≈ $0.42, maks. $0.44)
uv run ragger-bench generate              # PŁATNE: OpenRouter, wymaga OPENROUTER_API_KEY; zapis po każdym wywołaniu, stop przy 401/402/429
uv run ragger-bench review                # http://127.0.0.1:8766 — akceptuj / popraw / odrzuć
uv run ragger-bench promote               # zaakceptowani → golden/golden-v1.yaml (nie nadpisuje; --version golden-vN, --force)
uv run ragger-bench validate golden/golden-v1.yaml [--schema-only]
```

Stan 2026-11-29: korpus PKO zaimportowany i wyekstrahowany (119 dokumentów, 660 stron);
kandydatów jeszcze nie ma — płatny `generate` czeka na budżet właściciela.
Przepływ: `docs/architecture/golden-set.html`.

Pliki:

| Ścieżka | W repo | Zawartość |
|---|---|---|
| `corpus/manifest.yaml` | tak | `id`, `file` (względem `corpus/`), `url`, `bank`, `type`, `version_date`, `sha256`, `pages` |
| `../dane/<Bank>/`, `corpus/pdf/` | nie | PDF-y i manifest banku (np. `dane/PKOBP/`); katalog `dane/` poza repo |
| `corpus/pages/` | nie | tekst stron z Doclinga (markdown, tabele z `|`) |
| `golden/candidates.yaml` | tak | kandydaci z generatora + status przeglądu |
| `golden/golden-v1.yaml` | tak | zaakceptowane case'y |

Klucz `OPENROUTER_API_KEY` ustaw lokalnie (np. `export` albo `.env` poza repo,
zob. `.env.example`). Generator nie zapisuje klucza ani treści błędów dostawcy.

Testy: `uv run pytest`, `uv run ruff check .`, `uv run mypy` — cookbook w
`docs/testing-strategy.md` §7.

# Faza I — kontrola golden i przebieg właściciela

## QA-17 (lokalnie)

Od D-149 CI nie uruchamia bramki ani raportu dowodów; po zmianach w `bench/` z tego katalogu uruchom `uv run python -m ragger_bench.quality_gate --min-hit 0.75 --min-recall 0.75`. Fixture `fixtures/gate.json` zawiera ID pierwszych pięciu przypadków każdego z czterech rodzajów z dowodami w golden v1 i teksty ich 11 różnych stron z cache Docling (8 dokumentów). Przy odświeżaniu pobierz aktualne strony z ekstrakcji sprawdzonej względem SHA-256 manifestu, zachowaj kolejność ID i przejrzyj diff. Pytania i oczekiwane dowody zawsze pochodzą z bieżącego golden.

SQLite FTS5 sortuje strony według BM25, następnie ID dokumentu i numeru strony. Matcher QA-05 sprawdza dokument, stronę i znormalizowany cytat w pierwszych pięciu wynikach. Hit to odsetek pytań z przynajmniej jednym dowodem. Recall to średnia po pytaniach z udziału odnalezionych dowodów. Bramka wypisuje ID przypadków z niepełnym recall i kończy się błędem poniżej któregokolwiek progu. Bramka obejmuje lokalny ranking na małym korpusie. Pomiar produkcyjnych etapów kNN, RRF i rerank należy do QA-22.

**Progi zatwierdzone przez właściciela (2026-12-09):** minima 0,75 dla hit@5 i 0,75 dla średniego recall@5. Równość przechodzi. Progi dotyczą wyłącznie powyższych 20 ID.

## QA-19 po zmianie dokumentu

Po zmianie manifestu uruchom raport z `--previous-manifest` (przykład niżej). JSON zawiera ID przypadku, dokument, stronę i powód. Usunięcie dokumentu oznacza wszystkie wskazujące dowody do przeglądu. Przy nowej wersji raport wskazuje strony do weryfikacji. Właściciel może sprawdzić cytaty po ponownej ekstrakcji **aktualnych** PDF-ów (`ragger-bench extract --force` z opcjonalną grupą extract). Poprzedni cache strony może zawierać stary cytat.

Po operacji w katalogu uruchom odpowiedni raport z `bench/`. Podaj ID z manifestu lub UUID z mapy tego backendu. Polecenia czytają golden i wypisują JSON, co pozwala wywołać je również z procesu aktualizacji korpusu.

```bash
uv run python -m ragger_bench.evidence_review --deleted "$DOC_ID"
uv run python -m ragger_bench.evidence_review --updated "$DOC_ID" --fresh-pages corpus/pages
uv run python -m ragger_bench.evidence_review --previous-manifest /tmp/previous.yaml --fresh-pages corpus/pages
```

Dla wersji z żywego katalogu podaj cache wyekstrahowany z tego samego nowego PDF-u. Bez pewnego cache pomiń opcję: raport oznaczy dowody do sprawdzenia. Pusta lista oznacza zero dowodów wymagających przeglądu w danym porównaniu. Integracja CI obserwuje repozytorium; operacja wyłącznie przez API wymaga jawnego wywołania raportu.

## QA-22 — pełne 94 pytania wykonuje właściciel

1. Zainstaluj bench (`cd bench && uv sync --locked`), wybierz backend z zaindeksowanym korpusem i uprawnieniami do wszystkich dokumentów golden. Ustaw lokalnie `RAGGER_API_KEY` oraz `BENCH_BACKEND` (adres tego backendu). Sprawdź zgodność `corpus/doc_id_map.yaml` (UUID → ID manifestu) z wybraną instancją i wersjami PDF. Brak zgodnej mapy wymaga osobnego przygotowania ingestu i budżetu indeksacji.
2. Bezpłatna próba CLI, raportów i transportu HTTP na tymczasowym localhost: `uv run pytest -qs tests/test_phase_i_smoke.py`. Jeden rzeczywisty przypadek golden-v1, odpowiedź serwera testowego. Do oszacowania kosztu własnej konfiguracji właściciel może wykonać osobny smoke na backendzie poleceniem z punktu 3, podstawiając `golden/golden-smoke-1pct.yaml`, i odczytać czas oraz rozliczenie dostawców.
3. Tylko właściciel uruchamia pełne wyszukiwanie:

```bash
time uv run ragger-bench run --backend "$BENCH_BACKEND" --api-key-env RAGGER_API_KEY \
  --skip-ingest --golden golden/golden-v1.yaml --top-k 30
```

Runner wykonuje 94 sekwencyjne żądania. **Scenariusz planistyczny** przy 2–10 s i 0,001–0,01 USD za żądanie daje około **3–16 min i 0,09–0,94 USD** za wyszukiwanie. To założenia do podmiany po pomiarze smoke; obejmują łączny koszt etapów pojedynczego search, bez indeksacji. W konfiguracji całkowicie lokalnej koszt dostawców wynosi zero. Budżet czasu służy do odnotowania odchylenia.

4. Zachowaj parę JSON/Markdown z `bench/reports/`, SHA, konfigurację backendu i rzeczywisty koszt. Sprawdź 94 w `case_count`, 74 w `evaluated_count` i 20 w `skipped_abstain` dla tej wersji, przyczyny w `failures`, mapowanie UUID i metryki według etapów. Kod 0 runner zwraca już po jednym ocenionym przypadku. Niekompletny raport wymaga wyjaśnienia przed przyjęciem baseline.

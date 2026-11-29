# Frame — golden-set-v1 (QA-03, QA-04, wsparcie QA-20)

## Obserwowany problem

Ewaluacja (R-M4) i wszystkie decyzje „Do benchmarku” (D-06, D-07, D-77…) czekają
na golden set. Bez niego nie da się zmierzyć żadnego etapu pipeline'u.

## Czego potrzebuje właściciel

1. Korpusu 10–20 publicznych PDF z 3–5 polskich banków: tabele (TOiP, dokumenty
   dotyczące opłat) + proza (regulaminy). **Pobranie i `manifest.yaml` robi
   osobny agent** (decyzja właściciela z 2026-11-29); ta zmiana definiuje tylko
   format manifestu, który agent ma wypełnić.
2. Formatu golden case (quality-vision §2) i walidatora: schema, unikalne `id`,
   cytat faktycznie na wskazanej stronie.
3. Generatora ~150 kandydatów (Docling → tekst stron → OpenRouter
   `google/gemini-3.8-flash`) z automatyczną walidacją i odrzucaniem duplikatów.
4. Lokalnego widoku przeglądu (akceptuj / popraw / odrzuć), status w YAML, cel
   80–100 zaakceptowanych → `bench/golden/golden-v1.yaml`.

## Poza zakresem

Szkielet `backend/` (SH-05), Langfuse (QA-01/QA-10), dopasowanie dowodu do
chunków (QA-05), `ragger bench` (QA-06). Pakiet `bench/` jest samodzielny, żeby
nie czekać na SH-05.

## Kryteria akceptacji

- `uv run ragger-bench validate` odrzuca: zły schemat, zduplikowane `id`, cytat
  spoza strony, dokument spoza manifestu, niespójne `must_abstain`.
- `generate` bez klucza API kończy się czytelnym błędem; z `--dry-run` pokazuje
  plan kwot bez wywołań płatnych.
- `review` działa tylko na 127.0.0.1, zapis statusu przeżywa restart, edycja z
  nieznalezionym cytatem nie może zostać zaakceptowana.
- `promote` zapisuje tylko zaakceptowane case'y, które przechodzą walidator.

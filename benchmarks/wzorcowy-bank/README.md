# Wzorcowy bank — stały materiał benchmarkowy

Fikcyjny **Bank Kwarcowa Przystań S.A.** Wszystkie produkty, kwoty i procedury są wymyślone.
Ten sam dokument i te same 20 pytań służą do porównywania mechanizmów (Ragger, ElevenLabs,
Claude Code, „Analizuj i indeksuj”). Treść PDF i golden setu jest **zamrożona**: zmiana daje
nieporównywalne wyniki, więc wymaga nowej wersji golden setu (`golden-wzorcowy-v2`).

## Zawartość

| Plik | Co to jest |
|---|---|
| `dokument.md` | źródło (ok. 9 tys. słów) |
| `corpus/pdf/wzorcowy-bank-kwarcowa-przystan.pdf` | 21 stron A4 — to wgrywa się do mechanizmów |
| `corpus/pages/*.json` | tekst stron z Doclinga (do walidacji cytatów i mapowania) |
| `corpus/manifest.yaml` | manifest w formacie `ragger-bench` (sha256 PDF) |
| `golden/golden-wzorcowy-v1.yaml` | 20 przypadków w formacie golden setów Raggera |
| `build_pdf.py`, `map_chunks.py` | generowanie PDF i mapowanie chunków |

Pytania: 12 prostych (fakt, tabela, w tym potoczne), 3 wieloetapowe, 2 pułapki produktowe
(tag `pulapka-produktowa`: pytanie nie wskazuje produktu, więc dobra odpowiedź wymienia różnice)
i 3 `must_abstain`. Status: `review_status: pending` — właściciel jeszcze ich nie przejrzał.

Pułapki w dokumencie: podobne nazwy produktów (rodzina „Bursztyn”), tabela nowa (od 1.07.2026)
i archiwalna, progi, wyjątki, maskowane `[telefon]` i `[email]`, fakty rozrzucone po sekcjach.

## Benchmark ElevenLabs, Claude Code i innych

1. Wgraj **tylko** PDF (nie `dokument.md` i nie ten katalog — golden set zawiera odpowiedzi).
   Claude Code uruchom w pustym katalogu z samym PDF.
2. Zadaj każde `query` w osobnej, świeżej rozmowie, bez dopowiadania.
3. Oceń odpowiedź względem `expected_facts` (wszystkie muszą paść) i `reference_answer`.
   Dla `must_abstain: true` dobra odpowiedź mówi, że informacji nie ma; zgadywanie to błąd.
4. `expected_evidence` (dosłowny cytat + strona) pokazuje, skąd powinna pochodzić odpowiedź.

## Ewaluacja retrieval w Raggerze

Z katalogu repo, na **własnym** backendzie (nie współdzielonym `:8000`): własny port,
`RAGGER_DATA_DIR`, `QDRANT_COLLECTION` i klucz ze scope `read,write,groups`.

```bash
# 1. backend (zmienne jak wyżej wyeksportowane w powłoce; --env-file ich nie nadpisuje)
uv run --project backend --group ingest --env-file .env uvicorn ragger.main:app --port 8031
# 2. grupa i upload
curl -X POST http://127.0.0.1:8031/v1/groups -H "Authorization: Bearer $RAGGER_API_KEY" \
  -H 'content-type: application/json' -d '{"name":"benchmark-wzorcowy","slug":"benchmark-wzorcowy"}'
curl -X POST http://127.0.0.1:8031/v1/documents -H "Authorization: Bearer $RAGGER_API_KEY" \
  -F 'files[]=@benchmarks/wzorcowy-bank/corpus/pdf/wzorcowy-bank-kwarcowa-przystan.pdf;type=application/pdf' \
  -F group_id=benchmark-wzorcowy
# 3. po zakończeniu joba: mapowanie chunków (doc_id z odpowiedzi uploadu)
uv run --project bench python benchmarks/wzorcowy-bank/map_chunks.py \
  --backend http://127.0.0.1:8031 --doc-id <doc_id>
# 4. ewaluacja (bez --env-file: nie publikuje nic do Langfuse)
uv run --project bench ragger-bench --root benchmarks/wzorcowy-bank run \
  --golden golden/golden-wzorcowy-v1.yaml --backend http://127.0.0.1:8031 \
  --skip-ingest --api-key-env RAGGER_API_KEY
```

`run` bez `--skip-ingest` wgrałby PDF do domyślnej grupy — używaj kroków 2–3.

## Po zmianie chunkera

Wgraj PDF od nowa (usuń stary dokument z grupy) i powtórz kroki 3–4. `chunk_id` zależy od
`doc_id`, numeru i treści chunka, więc zmienia się przy **każdym** nowym wgraniu;
`content_hash` zmienia się tylko, gdy zmieni się treść chunka. Metryki nie korzystają z tych pól:
trafienie to dokument + strona + dosłowny cytat, więc wyniki przed i po zmianie są porównywalne.
`map_chunks.py` przerywa z błędem, gdy jakiś cytat nie mieści się w żadnym chunku — to sygnał,
że nowy chunker rozciął dowód.

Po zmianie parsera (Docling) odśwież też `corpus/pages`:
`uv run --project bench --extra extract ragger-bench --root benchmarks/wzorcowy-bank extract --force`.

`build_pdf.py` (Chrome headless) uruchamiaj tylko przy nowej wersji dokumentu: PDF nie jest
bajtowo powtarzalny, więc po przebudowie trzeba zaktualizować `sha256` w manifeście.

## Wynik bazowy (2026-12-25, commit `1d22b75`, jeden przebieg)

108 chunków, `top_k=30`, domyślny lejek (serwer zwraca maks. 5 fragmentów).
17 ocenionych przypadków; `must_abstain` runner pomija.

| Przebieg | Etap | hit@1 | hit@5 | recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| domyślny | BM25 | 70,6% | 76,5% | 73,5% | 0,691 | 0,720 |
| domyślny | RRF | 70,6% | 82,4% | 79,4% | 0,721 | 0,757 |
| domyślny | rerank (15 przyp.) | 86,7% | 93,3% | 90,0% | 0,850 | 0,883 |
| `decider=none` | RRF | 47,1% | 100% | 95,1% | 0,605 | 0,730 |
| `decider=none` | rerank | 70,6% | 100% | 95,1% | 0,760 | 0,846 |

- W domyślnym lejku 3 przypadki (`kp-03`, `kp-13`, `kp-14`) zwracają `abstain=true` bez
  fragmentów, choć dowód jest w dokumencie: filtr Gemini Decisions odrzuca wszystkich
  kandydatów. Bez filtra każdy z 17 przypadków ma trafienie w top 5.
- Wiersz rerank domyślnego przebiegu liczy tylko przypadki, w których rerank coś zwrócił (15),
  więc zawyża wynik; do porównań bierz RRF (17).
- Trzy pytania `must_abstain` (sprawdzone osobno) zwracają `abstain=true` — 3/3.
- Zapisany koszt obu przebiegów i sprawdzeń: 0,049 USD (bez embeddingów indeksowania).

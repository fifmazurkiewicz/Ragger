# Frame — sh-04-adr (SH-04)

## Problem

Decyzje o stacku, granicach serwisu i API są rozproszone w ~100 wpisach
`docs/vision.md`. Szkielet (SH-05) i SimplyBot potrzebują jednego, jawnego
źródła: co jest w Raggerze, a co poza nim, ile może trwać `/search` i jak
dokładnie wygląda kontrakt, który SimplyBot konsumuje.

## Ból, nie rozwiązanie

- SimplyBot (voicebot) jest wrażliwy na latencję: cisza w rozmowie > ~1,5 s jest
  odczuwalna. Bez budżetu nie wiadomo, kiedy Drex Max / Cohere mają fallback.
- Bez jawnego kontraktu SimplyBot i Ragger rozjadą się przy pierwszej zmianie
  pól (`sources`, `trace_id`, grupy).

## Zakres

ADR 0001 (stack, granice, budżet latencji), kontrakt OpenAPI `POST /v1/search`.
Poza zakresem: `/answer` w szczegółach (API-02), MCP (API-05), ingest
(`docs/ingest-api.md` już istnieje).

## Akceptacja

Właściciel potwierdza ADR i budżet (Q-47) → SH-04 Done → SH-05 można zlecić.

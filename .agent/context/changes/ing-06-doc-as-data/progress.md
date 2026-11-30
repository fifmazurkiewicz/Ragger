# ING-06 — treść dokumentów jako dane, nie instrukcje

Kolejka właściciela (2026-11-30): ING-08 → ING-11 → ING-10 → **ING-06**. Wcześniej odłożone do
GUARDRAILS (D-117); właściciel przeniósł do aktywnej kolejki. Branch `feat/ing-06-doc-as-data`
od `origin/main`, bez dotykania plików PR #79 (ING-10: trash, qdrant, ingest API) ani jego
poprawki `Chunk.from_payload` (`drex.py`, `rerank.py`, `search_api.py`).

## Stan kodu (zweryfikowany, 2026-11-30)

- Ścieżka odpowiedzi (`answer_llm.py`): fragmenty i pytanie idą jako JSON w wiadomości `user`;
  `prompts/answer.md` mówi, że to niezaufane dane. Wynik walidowany ściśle (`extra="forbid"`,
  cytaty w zakresie, `finish_reason == stop`); źródła z zaufanych metadanych, nie z tekstu.
- Ścieżka Drex (`drex.py`): tekst dokumentu jest wklejany do pola `instructions` pytania `noul`
  razem z pytaniem użytkownika. To jedyne miejsce, gdzie treść dokumentu trafia w pole niosące
  instrukcje. Skutek wrogiego tekstu: zawyżone lub zaniżone P(tak) własnego chunka, tylko w
  granicach ACL użytkownika; dalej Cohere i odpowiedź LLM z walidacją. Zmiana kształtu żądania
  wymaga potwierdzenia kontraktu Drex Decisions API — **nie zmieniana w tym przyroście**.

## Scenariusze ryzyka (oceny do potwierdzenia przez właściciela)

| Scenariusz | Wpływ | Prawdop. | Test |
|---|---|---|---|
| Wrogi tekst PDF trafia do prompta systemowego lub zmienia strukturę wiadomości | wysoki | średnie | `test_hostile_fragment_text_stays_in_user_data_channel` |
| Model posłuszny wrogiemu tekstowi fałszuje źródło, dodaje pola lub formatuje poza kontraktem | wysoki | średnie | `test_model_obeying_injection_cannot_forge_output`, `test_sources_come_from_metadata_not_from_document_text` |
| Wrogi tekst steruje oceną Drex `noul` | średni | średnie | `test_drex_sends_document_text_only_inside_question_instructions` (charakteryzacja, luka udokumentowana) |

## Zakres i granice

- Zrobione: testy abuse (7) na istniejącym zachowaniu; zero zmian w `backend/src`.
- Nie zrobione: zmiana kształtu żądania Drex (potrzebny kontrakt API), usuwanie URL/markdown z
  odpowiedzi LLM, XSS w widokach (GR-01), realny model w testach (bez sieci).
- Weryfikacja: `pytest tests/test_document_injection.py` 7 passed; ruff check/format i mypy czyste.

# Evidence

RED: 6 wariantów test_d120_trace_question_and_returned_fragments nie przeszło: brak eventów trace-create. GREEN: po podłączeniu tracera wszystkie przechodzą. Brak emisji input/output przed poprawką stanowi bezpośredni dowód wykrywania regresji.

Backend: pytest -q -m "not integration": 128 passed, 4 skipped, 19 deselected; mypy src: clean. Testy prawdziwego Qdrant pozostają w CI. Bez wysyłania danych do Langfuse.

| Test | Zachowanie | Regresja | Zmiana wywołująca błąd |
|---|---|---|---|
| test_d120_trace_question_and_returned_fragments (JSON/SSE × fragments/empty/failure) | Pełne pytanie jako input, wynik jako output, wspólny trace ID, kod błędu bez wiadomości wyjątku, brak pytania w logach | Brak lub utrata treści w trace | Usunięcie input=body.query, trace.end lub zmiana ID |
| istniejące testy observability i QA-24 | Disabled bez kluczy, fail-open, brak sekretów w logach | Integracja ujawnia credential lub blokuje aplikację | Logowanie exception message, brak guard |

CI 46314143735: backend z prawdziwym Qdrant, backend-ingest, bench i Gitleaks passed. Frontend format check failed na 3 plikach main; poprawiono Prettier. Lokalnie frontend: lint/format/typecheck, 49 tests, build passed.

Deliberate break: tymczasowa zamiana input=body.query na input=None powoduje 6/6 failed; po odtworzeniu 6/6 passed. Źródło odtworzone bez zmian.
Niezależny follow-up review: trzy poprawki Prettier są semantycznie identyczne, brak znalezisk.

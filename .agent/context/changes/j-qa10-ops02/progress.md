Branch z origin/main; 94 przypadki. Brak kluczy w środowisku procesu. Weryfikacja OPS na izolowanej usłudze CI.

Implementacja i niezależny review wykonane. Poprawiono uwagi w reviews/review-decisions.md.
Dry-run jednego przypadku: OK. Launcher uv z ../.env: brak obu niepustych kluczy Langfuse; żadnych zapisów ani kosztów. Test protokołu na transporcie HTTP: OK.

PR #236: pierwszy CI zatrzymał backend i backend-ingest na E501. Format poprawiony. Bench lokalnie: 280 passed, 1 skipped. Diagram QA-10 przeszedł validate/deliver/check/browser-check. PR #234 dostarcza obsługę nadpisań etapów i decidera po stronie serwera.

W drugim CI bramka sieci w testach zablokowała połączenie Qdrant: test nie miał znacznika integration. Naprawiono oznaczenie i użyto wspólnej fixture server_url. Eksperyment używa endpointu OTLP v4 (wycofanie dataset-run-items w Cloud), odrębnego trace i backend_trace_id w metadanych.

# review-shortcuts — progress
- Plan: skróty A/C/P/←/→ w review.html (zastępują a/r/s/j/k), legenda, podpowiedzi na przyciskach, test, README.
- Done: review.html, tests/test_review.py::test_review_page_handles_new_shortcuts, README.
- Verify: ruff check/format, mypy, pytest (221 passed, 1 skipped).
- Risk: niskie (narzędzie lokalne; brak zmian danych/API). Brak testu przeglądarkowego — weryfikacja statyczna HTML.

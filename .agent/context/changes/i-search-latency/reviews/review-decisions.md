# Review decisions — i-search-latency

| ID | Severity | Disposition | Owner | Notes |
|---|---|---|---|---|
| IR-01 | Minor | Fix differently | agent | Keep `debug` wiring — corrects undefined name; not rolled back |
| IR-02 | Minor | Fix now | agent | Langfuse test asserts `search_outcome` |
| IR-03 | Info | Skip | agent | Defensive `_nlp is None` kept; re-eval if dead-code lint fails |
| IR-04 | Minor | Fix now | agent | `SEARCH_BUDGET_MS` constant |
| IR-05 | Minor | Fix now | agent | progress/evidence updated |

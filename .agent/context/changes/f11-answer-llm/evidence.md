# F11 evidence

Initial focused test red: answer_llm module absent. Green: 254 backend tests passed
with real loopback Qdrant, 4 optional ingest skipped. Ruff/mypy/build pass.
No paid calls or benchmark. No new dependency/settings or roadmap changes.

## Regression table

| Behavior (owner request / D-26, D-28, D-66) | Test | Regression caught |
|---|---|---|
| Answer cites authorized evidence and trusted metadata | grounded answer + SSE test | lost/incorrect source mapping |
| Empty retrieval/key missing incurs no generation cost | no candidates/key + API empty | accidental paid call |
| Invalid citations or refusal yields Nie wiem | parameterized output validation | unsupported citation accepted |
| Provider failure produces safe abstention once | HTTP/timeout/redirect/truncated tests | leaked secret, retry, partial answer |
| Foreign scope denied before generation | API denied group | content sent outside ACL |

Limitations: reference validation does not prove semantic grounding; no calibrated
Cohere score gate, section expansion, model-per-request or token streaming added.
Existing monitoring contract unchanged; answer-generation trace enrichment is not
part of this increment. Runtime OpenAPI describes SSE; typed answer payload is in
answer_llm.py. Independent review pending.

Independent reviewer approved; 23 focused tests passed. Added direct max-five and
multiple/deduplicated source mapping checks afterward. Deliberately removing
citation validation caused two focused failures; source restored.

Final full backend: 256 passed / 4 optional skips. Diagram validate, deliver, check
and browser-check passed; no manual visual inspection claimed.

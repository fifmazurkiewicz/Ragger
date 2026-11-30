# API-02 thin answer stub

Owner approved SSE stub: fragments then explicit Nie wiem, no LLM generation.
Reuse search authentication, scope validation, ACL and retrieval. No roadmap edits.

Risk map: docs/testing-strategy.md; source: owner request and D-115.
- Foreign scope/access leak: high impact / medium likelihood; API auth and scope tests.
- Placeholder mistaken for grounded answer: medium / medium; always abstain + stub flag.
- Malformed input/secrets echoed: high / low; safe validation inherited and tested.
- Broken SSE order / retrieval failure: medium / high; frames and error tests.

Canonical progress: implementation and checks underway; delivery via PR → CI → merge.

Implementation complete; independent review approved (8 focused tests).
Full backend 235 passed / 4 optional skips; lint/format/mypy/build green.
Delivery state and final CI are tracked by the GitHub PR for feat/f8-answer-stub.

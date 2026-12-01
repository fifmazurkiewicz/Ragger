# Evidence RT-04

## Verification

- Before implementation: test_answer_decomposition 5 failed, 4 passed (valid stubs).
- After implementation and review fixes: 20 new parameterized cases green.
- Targeted answer/decompose/conversation run: 79 passed before expanded scenarios.
- Final targeted answer/gate/conversations/decomposition: 59 passed.
- Full offline backend: `uv run pytest -m 'not integration' -q --tb=short`:
  **610 passed, 4 skipped, 29 deselected** (15.26 s).
- `uv run ruff check .`: pass; `uv run ruff format --check .`: 131 files formatted.
- `uv run mypy src`: success, 62 source files. `uv build`: sdist + wheel built.
- Independent reviewer: approve after fixes; own run 43 passed (decomposition/gate/conversations).
- REV-001: added test red on false [2] link, green after fix. Deliberately replacing
  source-membership guard with unconditional mapping again makes the same test fail;
  original implementation restored automatically.
- No live OpenRouter. Autouse conftest blocks network. Qdrant integration tests remain
  CI's service-container responsibility; no changes to ACL enforcement/search internals.

## Regression table

| Test | User behavior | Regression caught / breaking change |
|---|---|---|
| parts_have_separate_evidence… (2/3 × tokens on/off) | correct separate answers and compatible SSE | skip a part, mix sources or forward unvalidated tokens |
| abstention_and_refusal… | local lack of evidence/refusal, one whole conversation turn | global abstain or per-part persistence |
| one_part_preserves… (2 variants) | original question and legacy SSE | use altered singleton or add sections |
| foreign_scope… | 403 before decomposition | move scope validation after fan-out |
| section_retrieval_error… | safe HTTP 503, no incomplete saved turn | swallow retrieval failure or persist early |
| all_sections_abstain… (3 variants) | no claims for empty/weak/clarify parts | bypass threshold or gate |
| real_decomposer_failure… (4 variants) | original answer on invalid JSON/503/timeout/missing key | propagate provider failure |
| multiple_fragments… | contiguous ranks and narrowed scope | use changing list length or drop principal/scope |
| nested_decompose_class… | bounded fan-out | recursively split parts |
| abstaining_part_cannot_cite… | refusal cannot cite another section | remap arbitrary numeric brackets |
| compound_follow_up… | rewrite once and decompose next conversation question | keep history-only retrieve or rewrite parts again |

## Remaining limits

Tokens for compound answers are buffered until each section passes existing generator
validation; single-question raw token behavior is preserved. Retrieval completes before
SSE and failure returns HTTP 503. Real model quality/cost benchmark remains owner-only.

Diagram: docs/diagrams/rt-04-answer/candidate.json + rt-04-answer.html.
Archify showcase validate/deliver/check/browser-check pass; verification.md records
portable hashes. Automated browser inspection only; no perceptual review claimed.

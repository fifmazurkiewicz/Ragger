# F11 — finish F10 answer LLM

Owner requested: if no LLM on main finish F10; otherwise abstain without LLM.
Main 46ce820 still has stub. Implement on requested feat/f11-abstain from main.
Accepted scope: existing SSE fragments → answer → done; Gemini 3.8 Flash via
OpenRouter, citations [n] and trusted sources, no candidates → no LLM. No roadmap.

Risk scenarios (source: owner request, D-26/D-28/D-66, testing-strategy):
- Unsupported or out-of-range citations (medium/high): HTTP mock + SSE outcomes.
- No candidates consume provider budget (medium/medium): no-call HTTP test.
- Provider failure leaks secret or user content (high/low): synthetic HTTP error,
  logs/SSE no leak, stable abstention; no retry or redirects.
- Foreign group content reaches LLM (high/medium): route scope denial no-call,
  existing Qdrant ACL integration retained.

Implementation: pending; canonical delivery state follows GitHub PR.

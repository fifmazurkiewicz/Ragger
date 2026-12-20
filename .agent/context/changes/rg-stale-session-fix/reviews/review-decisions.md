# Review decisions — runda 1

## REV-001 — surowy kod 401 przy usuwaniu rozmowy

- Finding: `implementation-review.md#rev-001`
- Severity: high
- Impact: user / correctness
- Decision: Fix now
- Owner: implementer
- Rationale: mutacja DELETE korzysta z osobnej ścieżki błędu i narusza kryterium komunikatów.
- Status: verified
- Follow-up: wspólny mapper 401 i test `deleteConversation`.
- Evidence: `../../evidence.md`

## REV-002 — widoczne oznaczenia wewnętrzne w diagnostyce

- Finding: `implementation-review.md#rev-002`
- Severity: medium
- Impact: user / plan fidelity
- Decision: Fix now
- Owner: implementer
- Rationale: zgłoszenie wymaga przeniesienia takich identyfikatorów do tooltipów.
- Status: verified
- Follow-up: etykiety `SearchStageTrace`, badge stub i test wariantu diagnostycznego.
- Evidence: `../../evidence.md`

## REV-003 — globalny stan sesji nie odświeża się po admin login/logout

- Finding: `implementation-review.md#uzupełnienie-admin-session`
- Severity: high
- Impact: user / correctness
- Decision: Fix now
- Owner: implementer
- Rationale: bez synchronizacji UI nadal pokazuje „Niezalogowany” do przeładowania.
- Status: verified
- Follow-up: zdarzenie zmiany sesji, re-fetch `/v1/auth/me`, test bez reloadu.
- Evidence: `../../evidence.md`

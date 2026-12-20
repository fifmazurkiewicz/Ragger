# Plan RG-multi-client-isolation

## Acceptance

With two API keys assigned disjoint groups, each client sees its own records
and documents plus an explicitly shared document. `/v1/search` and
`/v1/answer` never expose private chunks across groups. Direct foreign-group
scope requests return 403; directly scoped foreign document IDs yield no
results. The catalog returns 404 for foreign documents. `external_id` and
record upserts remain scoped to the writing key principal.

## Risk map

| Scenario | Impact | Likelihood | Verification/source |
|---|---|---|---|
| Search/answer exposes private customer document | High | Medium | Real Qdrant two-key integration; `docs/testing-strategy.md` ACL risk, RG-multi-client-isolation |
| Catalog confirms another client's document | High | Medium | Existing two-key API behavior tests; `docs/acl.md`, RG-multi-client-isolation |
| Same record ID overwrites across clients | High | Medium | Two-key `/v1/records` behavior test on shared branch; RG-write-key-records |
| Shared group documents are incorrectly hidden | Medium | Medium | Real Qdrant integration includes one shared document |

## Scope

Extend the real-Qdrant ACL integration to exercise shared and private chunks
across `/v1/search` and `/v1/answer`; record/catalog scenarios remain covered
by focused two-key tests. Update the canonical ACL documentation.

# Plan RG-write-key-records

## Acceptance

`POST /v1/records` scopes record owner and external_id by authenticated
principal. The saved document and indexed chunks inherit that principal's
groups. Two keys may independently use and update the same external_id; each
client sees only records allowed by its groups.

## Risk map

| Scenario | Impact | Likelihood | Verification/source |
|---|---|---|---|
| One write key overwrites another client's record | High | Medium | HTTP behavioral test with two real keys and same external_id; `docs/acl.md`, RG-write-key-records |
| Chunk ACL differs from record ACL, leaking or hiding content | High | Medium | Assert owner and groups on indexed chunk and catalog; `docs/testing-strategy.md` ACL risk |
| Existing local mode stops writing under `local` | Medium | Low | Existing `test_records.py` local-mode coverage; D-60 and local R0 contract |

## Implementation

Use the authenticated principal's stable ID as owner key, and copy its groups
to both persisted document and indexed chunk. Preserve `local` principal for
open local mode. No migration needed because owner_id and group_ids already
exist; existing `record_keys` primary key already scopes external_id by owner.

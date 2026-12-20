"""F2: the one ACL rule for search, answer and the document catalog (docs/acl.md).

Who sees what:
- user session (cookie `ragger_session`): their private catalog (scope
  `user:<user_id>`) plus the groups of their memberships;
- API key: only the key's groups (no private catalog, no `owner_id`);
- local R0 (no `api_keys` configured): the server owner `local`, single tenant.

How a denial looks, for every principal:
- naming a group the principal does not hold (`scope.group_ids` on search/answer,
  an upload `target`) -> 403 and one `ragger.security` record `forbidden_group`;
- a document outside the principal is never confirmed: catalog routes -> 404
  `not_found`, `scope.doc_ids` on search/answer -> filtered out (empty / abstain).
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Sequence
from typing import Literal

from ragger.auth.keys import Principal
from ragger.contracts.ingest import SecurityLog

PERSONAL_GROUP_PREFIX = "user:"

security_log = logging.getLogger("ragger.security")


def personal_group(user_id: str) -> str:
    """ACL scope of a user's private catalog (POST /v1/documents target=owner).

    Group ids are UUIDs or [a-z0-9-] slugs, so the colon prefix cannot collide with a
    real group; only that user's session principal carries it."""
    return f"{PERSONAL_GROUP_PREFIX}{user_id}"


def session_groups(user_id: str, memberships: Iterable[str]) -> frozenset[str]:
    """Groups a user session holds: memberships plus the private catalog."""
    return frozenset(memberships) | {personal_group(user_id)}


def foreign_groups(held: Iterable[str], requested: Iterable[str]) -> list[str]:
    """Requested groups the principal does not hold, in request order."""
    allowed = set(held)
    return [group for group in requested if group not in allowed]


def log_forbidden_group(
    kind: Literal["local", "user", "api_key", "admin"],
    principal_id: str,
    group: str,
    trace_id: str,
) -> None:
    """The single security record of a 403 for a group (allowlisted fields only)."""
    record = SecurityLog(
        event="forbidden_group",
        principal_kind=kind,
        principal_id=principal_id,
        requested_group_id=group,
        trace_id=trace_id,
    )
    security_log.warning(record.model_dump_json())


def document_visible(
    principal: Principal, owner_id: str, group_ids: Sequence[str]
) -> bool:
    """Catalog side of the rule; the same condition as `qdrant.acl_filter`.

    A private-catalog document is visible only to its own user's session."""
    if principal.kind == "admin":
        return True
    if any(group.startswith(PERSONAL_GROUP_PREFIX) for group in group_ids):
        return principal.kind == "user" and list(group_ids) == [
            personal_group(principal.id)
        ]
    return principal.can_access(owner_id, list(group_ids))


def chunk_visible_to_search_principal(
    *,
    kind: Literal["local", "user", "api_key", "admin"],
    principal_id: str | None,
    owner_id: str | None,
    group_ids: Sequence[str],
    chunk_owner_id: str,
    chunk_group_ids: Sequence[str],
) -> bool:
    """ACL for GET /v1/chunks/{id}: same grants as search (D-122).

    Maps the search-path principal shape onto `document_visible` without
    logging chunk text."""
    auth = Principal(
        kind=kind,
        id=principal_id or owner_id or "unknown",
        owner_id=owner_id,
        group_ids=frozenset(group_ids),
    )
    return document_visible(auth, chunk_owner_id, chunk_group_ids)

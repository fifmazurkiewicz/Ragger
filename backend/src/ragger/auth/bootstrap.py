"""Idempotent local API-key bootstrap from `RAGGER_API_KEY` (no rotate on restart)."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Literal

from ragger.auth.keys import (
    DEFAULT_RATE_LIMIT,
    ApiKeyService,
    parse_key_id,
)
from ragger.db.users import LoginTaken, UserStore

log = logging.getLogger("ragger.auth")

LOCAL_APP = "local"
LOCAL_GROUP = "local"
Result = Literal["skipped", "invalid", "created", "exists", "reactivated"]


def ensure_env_api_key(
    service: ApiKeyService,
    raw_key: str,
    *,
    app_name: str = LOCAL_APP,
    group_slug: str = LOCAL_GROUP,
    scopes: list[str] | None = None,
    extra_groups: Sequence[str] = (),
    explicit_scopes: Sequence[str] = (),
) -> Result:
    """Register the exact env key for the local/UI app if missing; never rotate.

    Same plaintext key twice → one active row (idempotent). Empty key → skipped.
    Malformed key → invalid (logged; startup continues).
    `extra_groups` (slugs, e.g. `simplybot`) are created if absent and granted to
    the key additively on every start; memberships are never removed.
    `explicit_scopes` (RAGGER_API_KEY_SCOPES) are set on the key on every start,
    also on an existing one and also when narrowing; empty = default read,write
    for a new key and existing scopes untouched. Unknown scope → ValueError.
    """
    key = raw_key.strip()
    if not key:
        return "skipped"
    if parse_key_id(key) is None:
        log.warning("env_api_key_invalid_format")
        return "invalid"
    wanted = sorted({s.strip() for s in explicit_scopes if s.strip()})
    resolved_scopes = wanted or (
        list(scopes) if scopes is not None else ["read", "write"]
    )
    known_ids = {gid for gid, _ in service.list_groups()}
    group_id = (
        group_slug if group_slug in known_ids else service.group_id_by_name(group_slug)
    )
    if group_id is None:
        group_id = service.create_group(group_slug, slug=group_slug)
    apps = dict(service.list_applications())
    if app_name not in apps:
        service.create_application(app_name, [group_id])
    status = service.ensure_plaintext_key(
        key,
        app_name=app_name,
        group_ids=[group_id],
        scopes=resolved_scopes,
        rate_limit_per_minute=DEFAULT_RATE_LIMIT,
    )
    if wanted:
        service.ensure_key_scopes(parse_key_id(key) or "", wanted)
    extra = sorted({g.strip() for g in extra_groups if g.strip()} - {group_id})
    if extra:
        known = {gid for gid, _ in service.list_groups()}
        usable: list[str] = []
        for slug in extra:
            try:
                if slug not in known:
                    service.create_group(slug, slug=slug)
            except ValueError:
                log.warning("env_api_key_group_invalid")
                continue
            usable.append(slug)
        if usable:
            service.ensure_key_groups(parse_key_id(key) or "", usable)
    log.info("env_api_key_bootstrap status=%s app=%s", status, app_name)
    return status


AdminResult = Literal["skipped", "invalid", "created", "exists"]


def ensure_admin_user(store: UserStore, login: str, password: str) -> AdminResult:
    """Create the first admin from ADMIN_LOGIN/ADMIN_PASSWORD only when no user exists.

    Never overwrites or resets: later env changes do not touch existing accounts.
    A password under the policy minimum is refused (logged, startup continues).
    """
    login = login.strip()
    if not login or not password:
        return "skipped"
    if store.count() > 0:
        return "exists"
    try:
        store.create_user(login, password, "admin")
    except LoginTaken:
        return "exists"
    except ValueError:
        log.warning("admin_bootstrap_invalid_credentials")
        return "invalid"
    log.info("admin_bootstrap status=created")
    return "created"

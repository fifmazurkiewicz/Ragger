"""Idempotent local API-key bootstrap from `RAGGER_API_KEY` (no rotate on restart)."""

from __future__ import annotations

import logging
from typing import Literal

from ragger.auth.keys import (
    DEFAULT_RATE_LIMIT,
    SCOPES,
    ApiKeyService,
    parse_key_id,
)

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
) -> Result:
    """Register the exact env key for the local/UI app if missing; never rotate.

    Same plaintext key twice → one active row (idempotent). Empty key → skipped.
    Malformed key → invalid (logged; startup continues).
    """
    key = raw_key.strip()
    if not key:
        return "skipped"
    if parse_key_id(key) is None:
        log.warning("env_api_key_invalid_format")
        return "invalid"
    resolved_scopes = list(scopes) if scopes is not None else list(SCOPES)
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
    log.info("env_api_key_bootstrap status=%s app=%s", status, app_name)
    return status

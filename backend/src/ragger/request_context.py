"""Correlation ids a client may send with a request (traces and logs)."""

from __future__ import annotations

import re

from starlette.requests import Request

# Narrow on purpose: these values end up in logs and Langfuse filters.
_ID = re.compile(r"[A-Za-z0-9._:@-]{1,128}")


def client_id(request: Request, header: str) -> str | None:
    """Header value when it looks like an identifier; anything else is ignored."""
    value = request.headers.get(header, "").strip()
    return value if _ID.fullmatch(value) else None

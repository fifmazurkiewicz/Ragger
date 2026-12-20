"""Shared session-cookie response contract."""

import hmac

from fastapi import Request

SESSION_COOKIE = "ragger_session"
INVALID_SESSION_HEADER = "X-Ragger-Session-Invalid"


def is_admin_session(request: Request, token: str | None) -> bool:
    """Whether token is the configured dev-admin session secret."""
    secret: str = getattr(request.app.state, "admin_session_secret", "") or ""
    return bool(
        token and secret and hmac.compare_digest(token.encode(), secret.encode())
    )


def clear_stale_session_headers() -> dict[str, str]:
    """Headers for a rejected session, including an immediate browser cleanup."""
    return {
        INVALID_SESSION_HEADER: "1",
        "Set-Cookie": (
            f'{SESSION_COOKIE}=""; Path=/; Max-Age=0; '
            "Expires=Thu, 01 Jan 1970 00:00:00 GMT; HttpOnly; SameSite=lax"
        ),
    }

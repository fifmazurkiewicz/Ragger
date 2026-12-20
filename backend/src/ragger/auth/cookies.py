"""Shared session-cookie response contract."""

SESSION_COOKIE = "ragger_session"
INVALID_SESSION_HEADER = "X-Ragger-Session-Invalid"


def clear_stale_session_headers() -> dict[str, str]:
    """Headers for a rejected session, including an immediate browser cleanup."""
    return {
        INVALID_SESSION_HEADER: "1",
        "Set-Cookie": (
            f'{SESSION_COOKIE}=""; Path=/; Max-Age=0; '
            "Expires=Thu, 01 Jan 1970 00:00:00 GMT; HttpOnly; SameSite=lax"
        ),
    }

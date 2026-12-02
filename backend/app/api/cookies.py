"""Auth tokens live in httpOnly cookies: JavaScript (and XSS) cannot read them.

SameSite=Lax keeps them off cross-site POST requests, which is the CSRF protection
together with JSON-only request bodies.
"""

from fastapi import Response

from app.core.config import get_settings

ACCESS_COOKIE = "sm_access"
REFRESH_COOKIE = "sm_refresh"
ACCESS_COOKIE_PATH = "/api"
# The refresh token is only ever sent to /api/auth/refresh and /api/auth/logout.
REFRESH_COOKIE_PATH = "/api/auth"


def set_auth_cookies(response: Response, *, access_token: str, refresh_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        ACCESS_COOKIE,
        access_token,
        max_age=settings.access_token_ttl_minutes * 60,
        path=ACCESS_COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )
    response.set_cookie(
        REFRESH_COOKIE,
        refresh_token,
        max_age=settings.refresh_token_ttl_days * 24 * 60 * 60,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )


def clear_auth_cookies(response: Response) -> None:
    settings = get_settings()
    for name, path in ((ACCESS_COOKIE, ACCESS_COOKIE_PATH), (REFRESH_COOKIE, REFRESH_COOKIE_PATH)):
        response.delete_cookie(
            name, path=path, httponly=True, secure=settings.cookie_secure, samesite="lax"
        )

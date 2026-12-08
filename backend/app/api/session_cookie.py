"""The session cookie a browser gets after signing in with the app password.

It is a PyJWT HS256 token whose key is derived from SESSION_SECRET and the password, so changing
either signs everyone out.
"""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Cookie

from app.config import settings

SESSION_COOKIE = "irai_session"
# The cookie is only needed by the API, which is under /api both locally and in the one-container image.
SESSION_COOKIE_PATH = "/api"
SESSION_LIFETIME = timedelta(days=7)
SESSION_ISSUER = "interview-ready-ai"

# Used when SESSION_SECRET is not set: sessions then end whenever the server restarts.
_fallback_session_secret = secrets.token_urlsafe(32)


def password_is_correct(password: str) -> bool:
    expected = settings.app_password
    # Compared in constant time, so the response time does not hint at how much of the password matched.
    return bool(expected) and hmac.compare_digest(password.encode("utf-8"), expected.encode("utf-8"))


def signing_key() -> str:
    # The password is part of the key, so changing APP_PASSWORD signs everyone out.
    secret = settings.session_secret or _fallback_session_secret
    return hashlib.sha256(f"{secret}\0{settings.app_password}".encode("utf-8")).hexdigest()


def session_token() -> str:
    now = datetime.now(timezone.utc)
    claims = {"iss": SESSION_ISSUER, "sub": "app", "iat": now, "exp": now + SESSION_LIFETIME}
    return jwt.encode(claims, signing_key(), algorithm="HS256")


def is_signed_in(session: str | None) -> bool:
    """Whether the session cookie is one this server issued and it has not expired."""
    if not settings.app_password or not session:
        return False
    try:
        jwt.decode(
            session,
            signing_key(),
            algorithms=["HS256"],
            issuer=SESSION_ISSUER,
            options={"require": ["iss", "sub", "exp"]},
        )
    except jwt.PyJWTError:
        return False
    return True


async def signed_in(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> bool:
    """FastAPI dependency: whether the request comes from a signed-in user rather than a guest."""
    return is_signed_in(session)


def cookie_is_secure() -> bool:
    # Local development runs over plain http; everywhere else the site is served over https.
    return settings.app_env != "local"

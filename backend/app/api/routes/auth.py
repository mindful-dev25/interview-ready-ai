"""A shared app password, switched on by setting APP_PASSWORD.

The frontend asks ``GET /auth`` whether a password is needed and whether this browser is already
signed in. ``POST /auth/sign-in`` checks the password; if it is right, the response sets a session
cookie, which the browser then sends with every other call. ``POST /auth/sign-out`` clears it.
"""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Cookie, HTTPException, Response, status

from app.config import settings
from app.schemas import AuthStatusResponse, PasswordSignInRequest

SESSION_COOKIE = "irai_session"
# The cookie is only needed by the API, which is under /api both locally and in the one-container image.
SESSION_COOKIE_PATH = "/api"
SESSION_LIFETIME = timedelta(days=7)
SESSION_ISSUER = "interview-ready-ai"

# Used when SESSION_SECRET is not set: sessions then end whenever the server restarts.
_fallback_session_secret = secrets.token_urlsafe(32)

router = APIRouter(prefix="/auth", tags=["auth"])


def password_is_correct(password: str) -> bool:
    expected = settings.app_password
    # Compared in constant time, so the response time does not hint at how much of the password matched.
    return bool(expected) and hmac.compare_digest(password.encode("utf-8"), expected.encode("utf-8"))


def _signing_key() -> str:
    # The password is part of the key, so changing APP_PASSWORD signs everyone out.
    secret = settings.session_secret or _fallback_session_secret
    return hashlib.sha256(f"{secret}\0{settings.app_password}".encode("utf-8")).hexdigest()


def _session_token() -> str:
    now = datetime.now(timezone.utc)
    claims = {"iss": SESSION_ISSUER, "sub": "app", "iat": now, "exp": now + SESSION_LIFETIME}
    return jwt.encode(claims, _signing_key(), algorithm="HS256")


def is_signed_in(session: str | None) -> bool:
    """Whether the session cookie is one this server issued and it has not expired."""
    if not session:
        return False
    try:
        jwt.decode(
            session,
            _signing_key(),
            algorithms=["HS256"],
            issuer=SESSION_ISSUER,
            options={"require": ["iss", "sub", "exp"]},
        )
    except jwt.PyJWTError:
        return False
    return True


def _cookie_is_secure() -> bool:
    # Local development runs over plain http; everywhere else the site is served over https.
    return settings.app_env != "local"


def _status(signed_in: bool) -> AuthStatusResponse:
    return AuthStatusResponse(sign_in_required=bool(settings.app_password), signed_in=signed_in)


async def require_sign_in(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> None:
    if settings.app_password and not is_signed_in(session):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Enter the app password to continue.")


@router.get("", response_model=AuthStatusResponse)
async def auth_status(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> AuthStatusResponse:
    return _status(bool(settings.app_password) and is_signed_in(session))


@router.post("/sign-in", response_model=AuthStatusResponse)
async def sign_in(payload: PasswordSignInRequest, response: Response) -> AuthStatusResponse:
    if not settings.app_password:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This server has no app password set.")
    if not password_is_correct(payload.password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="That password is not right.")

    response.set_cookie(
        SESSION_COOKIE,
        _session_token(),
        max_age=int(SESSION_LIFETIME.total_seconds()),
        path=SESSION_COOKIE_PATH,
        secure=_cookie_is_secure(),
        httponly=True,
        samesite="lax",
    )
    return _status(True)


@router.post("/sign-out", response_model=AuthStatusResponse)
async def sign_out(response: Response) -> AuthStatusResponse:
    response.delete_cookie(
        SESSION_COOKIE, path=SESSION_COOKIE_PATH, secure=_cookie_is_secure(), httponly=True, samesite="lax"
    )
    return _status(False)

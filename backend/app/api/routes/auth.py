"""Optional sign-in with the owner password, switched on by setting APP_PASSWORD.

Signing in is never required. A signed-in user has unlimited use; everyone else is a guest, with
daily limits (see ``app.api.usage``). ``GET /auth`` tells the frontend whether signing in is
possible, whether this browser is signed in, and what it has left today. ``POST /auth/sign-in``
checks the password; if it is right, the response sets a session cookie, which the browser then
sends with every other call. ``POST /auth/sign-out`` clears it.
"""

import logging
import math

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.api.dependencies import get_analysis_limit, get_revision_limit, get_sign_in_limiter
from app.api.session_cookie import (
    SESSION_COOKIE,
    SESSION_COOKIE_PATH,
    SESSION_LIFETIME,
    cookie_is_secure,
    password_is_correct,
    session_token,
    signed_in,
)
from app.api.usage import client_ip, usage_status
from app.config import settings
from app.core.rate_limiter import RateLimiter
from app.core.usage_limit import DailyLimit
from app.schemas import AuthStatusResponse, PasswordSignInRequest

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])


def _status(
    request: Request, is_signed_in: bool, analyses: DailyLimit, revisions: DailyLimit
) -> AuthStatusResponse:
    return AuthStatusResponse(
        sign_in_available=bool(settings.app_password),
        signed_in=is_signed_in,
        usage=usage_status(is_signed_in, client_ip(request), analyses, revisions),
    )


@router.get("", response_model=AuthStatusResponse)
async def auth_status(
    request: Request,
    is_signed_in: bool = Depends(signed_in),
    analyses: DailyLimit = Depends(get_analysis_limit),
    revisions: DailyLimit = Depends(get_revision_limit),
) -> AuthStatusResponse:
    return _status(request, is_signed_in, analyses, revisions)


@router.post("/sign-in", response_model=AuthStatusResponse)
async def sign_in(
    payload: PasswordSignInRequest,
    request: Request,
    response: Response,
    failures: RateLimiter = Depends(get_sign_in_limiter),
    analyses: DailyLimit = Depends(get_analysis_limit),
    revisions: DailyLimit = Depends(get_revision_limit),
) -> AuthStatusResponse:
    if not settings.app_password:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This server has no app password set.")

    ip = client_ip(request)
    wait = failures.wait(ip)
    if wait is not None:
        minutes = max(1, math.ceil(wait / 60))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many wrong passwords. Try again in {minutes} minute{'s' if minutes != 1 else ''}.",
            headers={"Retry-After": str(max(1, math.ceil(wait)))},
        )
    if not password_is_correct(payload.password):
        failures.hit(ip)
        logger.warning("Wrong app password from %s.", ip)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="That password is not right.")

    failures.clear(ip)
    response.set_cookie(
        SESSION_COOKIE,
        session_token(),
        max_age=int(SESSION_LIFETIME.total_seconds()),
        path=SESSION_COOKIE_PATH,
        secure=cookie_is_secure(),
        httponly=True,
        samesite="lax",
    )
    return _status(request, True, analyses, revisions)


@router.post("/sign-out", response_model=AuthStatusResponse)
async def sign_out(
    request: Request,
    response: Response,
    analyses: DailyLimit = Depends(get_analysis_limit),
    revisions: DailyLimit = Depends(get_revision_limit),
) -> AuthStatusResponse:
    response.delete_cookie(
        SESSION_COOKIE, path=SESSION_COOKIE_PATH, secure=cookie_is_secure(), httponly=True, samesite="lax"
    )
    return _status(request, False, analyses, revisions)

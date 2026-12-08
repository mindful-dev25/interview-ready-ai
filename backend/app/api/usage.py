"""Who is calling, and the daily limits that apply to guests.

Signing in is optional. A request with a valid session cookie comes from a signed-in user, who has
no limits. Any other request comes from a guest, limited per IP address by the daily limits in
``app.core.usage_limit``. The routes that call Claude reserve a use before the work starts and
release it if the work fails.
"""

import logging
import math
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request

from app.api.dependencies import get_analysis_limit, get_revision_limit
from app.api.session_cookie import signed_in
from app.config import settings
from app.core.usage_limit import DailyLimit, Use
from app.schemas import UsageStatus

logger = logging.getLogger(__name__)


def client_ip(request: Request) -> str:
    """The caller's IP address.

    uvicorn sets ``request.client`` from X-Forwarded-For when the request comes through the
    Next.js proxy on 127.0.0.1, taking the address the outermost proxy recorded, which the
    caller cannot forge.
    """
    return request.client.host if request.client else "unknown"


def usage_status(is_signed_in: bool, ip: str, analyses: DailyLimit, revisions: DailyLimit) -> UsageStatus:
    if is_signed_in:
        return UsageStatus(unlimited=True)
    return UsageStatus(unlimited=False, analyses=analyses.status(ip), revisions=revisions.status(ip))


def _wait_text(next_available_at: datetime | None) -> str:
    if next_available_at is None:
        return ""
    seconds = max(1, math.ceil((next_available_at - datetime.now(timezone.utc)).total_seconds()))
    if seconds > 3600:
        hours = math.ceil(seconds / 3600)
        return f" Try again in {hours} hours"
    minutes = math.ceil(seconds / 60)
    return f" Try again in {minutes} minute{'s' if minutes != 1 else ''}"


def _reserve(limit: DailyLimit, ip: str, one: str, many: str) -> Use:
    use = limit.reserve(ip)
    if use is not None:
        return use

    allowance = limit.status(ip)
    can_sign_in = bool(settings.app_password)
    if allowance.limit == 0:
        detail = f"Guests cannot start {many} on this server."
        if can_sign_in:
            detail += " Sign in with the app password to continue."
    else:
        used = f"all {allowance.limit} {many}" if allowance.limit > 1 else f"your 1 {one}"
        detail = f"You have used {used} for today."
        wait = _wait_text(allowance.next_available_at)
        if wait and can_sign_in:
            detail += f"{wait}, or sign in with the app password for unlimited use."
        elif wait:
            detail += f"{wait}."
        elif can_sign_in:
            detail += " Sign in with the app password for unlimited use."
    logger.warning("Guest daily limit for %s reached by %s.", limit.kind, ip)
    headers = {}
    if allowance.next_available_at is not None:
        retry_after = math.ceil((allowance.next_available_at - datetime.now(timezone.utc)).total_seconds())
        headers["Retry-After"] = str(max(1, retry_after))
    raise HTTPException(status_code=429, detail=detail, headers=headers or None)


class GuestAllowance:
    """Reserves a guest's use of one daily allowance when the route is about to call Claude.

    Routes reserve inside the handler rather than in a dependency, so a request that fails
    validation uses nothing, and the report route reserves only when its saved report is out of
    date. A signed-in user gets None: there is nothing to reserve or release.
    """

    def __init__(self, is_signed_in: bool, ip: str, limit: DailyLimit, one: str, many: str) -> None:
        self._is_signed_in = is_signed_in
        self._ip = ip
        self._limit = limit
        # What the allowance is of, for the refusal message: "analysis" and "analyses".
        self._one = one
        self._many = many

    def reserve(self) -> Use | None:
        """Refuses with 429 when the guest has used everything for today."""
        if self._is_signed_in:
            return None
        return _reserve(self._limit, self._ip, self._one, self._many)


async def analysis_allowance(
    request: Request,
    is_signed_in: bool = Depends(signed_in),
    limit: DailyLimit = Depends(get_analysis_limit),
) -> GuestAllowance:
    return GuestAllowance(is_signed_in, client_ip(request), limit, "analysis", "analyses")


async def revision_allowance(
    request: Request,
    is_signed_in: bool = Depends(signed_in),
    limit: DailyLimit = Depends(get_revision_limit),
) -> GuestAllowance:
    """Answer revisions and final reports share one allowance."""
    return GuestAllowance(is_signed_in, client_ip(request), limit, "revision or report", "revisions and reports")


def release(use: Use | None) -> None:
    if use is not None:
        use.release()

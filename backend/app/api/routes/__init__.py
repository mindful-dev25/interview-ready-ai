"""API routers, combined into a single ``router`` mounted under ``/api``.

Signing in is optional: every route is open to guests. The routes that call Claude apply the
guests' daily limits themselves (see ``app.api.usage``).
"""

from fastapi import APIRouter

from app.api.routes import analysis, auth, health, report, resume, review

router = APIRouter()
router.include_router(health.router)
router.include_router(auth.router)
router.include_router(resume.router)
router.include_router(analysis.router)
router.include_router(review.router)
router.include_router(report.router)

__all__ = ["router"]

"""Application entry point.

One FastAPI app serves the SPA, the mobile app and API keys under ``/api/v1``.
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import get_settings
import app.models  # noqa: F401  (registers every table)
from app.modules.activities.routes import router as activities_router
from app.modules.auth.routes import router as auth_router
from app.modules.exercises.routes import router as exercises_router
from app.modules.gear.routes import router as gear_router
from app.modules.goals.routes import router as goals_router
from app.modules.opengym_compat.account import router as opengym_account_router
from app.modules.opengym_compat.calendar import router as calendar_router
from app.modules.opengym_compat.coach import router as coach_router
from app.modules.opengym_compat.media import router as media_router
from app.modules.opengym_compat.oidc import router as oidc_router
from app.modules.opengym_compat.passkeys import router as passkeys_router
from app.modules.opengym_compat.push import router as push_router
from app.modules.opengym_compat.routes import router as opengym_router
from app.modules.permissions.routes import router as permissions_router
from app.modules.sharing.dashboard import router as sharing_dashboard_router
from app.modules.sharing.routes import router as sharing_router
from app.modules.stats.routes import router as stats_router
from app.modules.sync.routes import router as sync_router
from app.modules.training.routes import router as training_router
from app.modules.visualisations.routes import router as visualisations_router

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version=settings.api_version,
    docs_url=f"{settings.root_path}/docs",
    openapi_url=f"{settings.root_path}/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "X-Client-Type",
        "X-Device-Id",
        "Idempotency-Key",
        "If-Match",
    ],
    expose_headers=["content-location", "retry-after", "ETag"],
)

for router in (auth_router, exercises_router, gear_router, goals_router, training_router, activities_router, stats_router, sync_router, visualisations_router, permissions_router):
    app.include_router(router, prefix=settings.root_path)

# openGym's own front end talks to /api, unversioned, exactly as its server did.
app.include_router(sharing_router)
app.include_router(sharing_dashboard_router)
app.include_router(opengym_router)
app.include_router(opengym_account_router)
app.include_router(passkeys_router)
app.include_router(oidc_router)
app.include_router(calendar_router)
app.include_router(media_router)
app.include_router(coach_router)
app.include_router(push_router)


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception) -> JSONResponse:
    """Answer a bug in the documented error shape rather than a bare 500."""

    return JSONResponse(
        status_code=500,
        content={"type": "urn:fu:error:server-error", "title": "server-error"},
    )


@app.on_event("startup")
def check_configuration() -> None:
    """Refuse to start with a configuration that would fail silently.

    A Coach URL with no shared secret is the one that matters: the service answers
    every call with 401 and the app shows "not set up", which looks like a missing
    feature rather than a missing setting.
    """

    import logging

    if settings.coach_url and not settings.coach_secret:
        raise RuntimeError(
            "FU_COACH_URL is set but FU_COACH_SECRET is empty: the Coach service would "
            "refuse every request. Set the same secret on both, or clear FU_COACH_URL."
        )
    if settings.coach_secret and not settings.coach_url:
        logging.getLogger(__name__).warning(
            "FU_COACH_SECRET is set but FU_COACH_URL is empty: no Coach will run"
        )
    if settings.oidc_issuer and not settings.oidc_client_id:
        logging.getLogger(__name__).warning(
            "FU_OIDC_ISSUER is set but FU_OIDC_CLIENT_ID is empty: no SSO button will appear"
        )


@app.get(f"{settings.root_path}/about")
def about() -> dict[str, str]:
    """Name, version and licence of this server."""

    return {
        "name": settings.app_name,
        "version": settings.api_version,
        "license": "AGPL-3.0-or-later",
    }


@app.get(f"{settings.root_path}/public/server-settings")
def server_settings() -> dict[str, object]:
    """What a phone reads before it signs in.

    Endurain's own app calls this on connect to tell a server of ours from
    anything else that answered, so it stays public and answers even while the
    database is being upgraded: nothing here touches the database.
    """

    return {
        "name": settings.app_name,
        "version": settings.api_version,
        "license": "AGPL-3.0-or-later",
        "is_signup_enabled": True,
        "is_oidc_enabled": False,
        "requires_email_verification": False,
        "units": "metric",
        "api": "v1",
    }


@app.get(f"{settings.root_path}/health")
def health() -> dict[str, str]:
    """Liveness plus a database round trip."""

    from sqlalchemy import text

    from app.core.db import get_engine

    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        db_state = "ok"
    except Exception:
        db_state = "unavailable"
    return {"status": "ok" if db_state == "ok" else "degraded", "database": db_state}


# Serve the built front end when one is present, so the app and the API share an
# origin exactly as they do behind nginx in docker-compose. Mounted last, so
# /api/* keeps winning.
from pathlib import Path as _Path

from fastapi.staticfiles import StaticFiles as _StaticFiles

_web_dist = _Path(__file__).resolve().parents[2] / "web" / "dist"
if _web_dist.is_dir():
    app.mount("/", _StaticFiles(directory=str(_web_dist), html=True), name="web")

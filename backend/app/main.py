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
from app.modules.sync.routes import router as sync_router
from app.modules.training.routes import router as training_router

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

for router in (auth_router, exercises_router, training_router, activities_router, sync_router):
    app.include_router(router, prefix=settings.root_path)


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception) -> JSONResponse:
    """Answer a bug in the documented error shape rather than a bare 500."""

    return JSONResponse(
        status_code=500,
        content={"type": "urn:fu:error:server-error", "title": "server-error"},
    )


@app.get(f"{settings.root_path}/about")
def about() -> dict[str, str]:
    """Name, version and licence of this server."""

    return {
        "name": settings.app_name,
        "version": settings.api_version,
        "license": "AGPL-3.0-or-later",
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

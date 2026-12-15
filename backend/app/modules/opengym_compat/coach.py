"""The Coach, proxied to openGym's own coach service.

The Coach is openGym's largest single feature: prompts, a job queue, payload
builders, provider adapters and a validator, 6,345 lines of it. Rewriting that in
Python would be a different coach speaking a protocol the vendored front end does
not know, so this backend does not rewrite it. `coach/` holds openGym's own module,
unchanged, served by `coach/server.mjs` on its own port, and this module is the
only thing allowed to call it.

The substitute for the paid provider is the admin's choice in the app, and the one
this project ships configured for is a local model through Ollama (MIT), reached
over its OpenAI-compatible endpoint: no account, no per-token bill, nothing leaves
the machine.

What this module guarantees:

- the coach service is never reachable from a browser: the shared secret is added
  here, and only here;
- the user is resolved from the session before anything is forwarded, and the
  service is told who it is, so one profile cannot read another's Coach;
- with no service configured, the answer is openGym's own "off" refusal
  (`503`, `code: off`), so its screens show the state they were designed to show
  instead of an empty page.
"""

from __future__ import annotations

from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session as DbSession

from app.core.config import get_settings
from app.core.db import get_db
from app.modules.opengym_compat.routes import _current

router = APIRouter(prefix="/api", tags=["opengym-coach"])

# A proxy, not a contract: openGym's own routes live in coach/ and are documented
# there, so these catch-alls stay out of this API's OpenAPI document.
METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]

OFF = {"error": "the Coach is not set up on this instance", "code": "off"}


def _client() -> httpx.AsyncClient:
    """The HTTP client used to reach the coach service. Tests replace this."""

    return httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=5.0))


async def _forward(request: Request, path: str, db: DbSession) -> Response:
    settings = get_settings()
    if not settings.coach_url:
        return JSONResponse(status_code=503, content=OFF)

    user = _current(request, db)
    if user is None:
        return JSONResponse(status_code=401, content={"error": "not signed in"})

    body = await request.body()
    headers = {
        "x-fu-secret": settings.coach_secret,
        "x-fu-user": str(user.id),
        "x-fu-user-name": user.username,
        "x-fu-admin": "1" if user.is_admin else "0",
    }
    if body:
        headers["content-type"] = request.headers.get("content-type", "application/json")

    url = f"{settings.coach_url.rstrip('/')}{path}"
    async with _client() as client:
        try:
            upstream = await client.request(
                request.method, url, content=body or None, headers=headers, params=dict(request.query_params)
            )
        except httpx.HTTPError:
            # The service is down: say so in a way the app already understands.
            return JSONResponse(
                status_code=503,
                content={"error": "the Coach is not answering right now", "code": "off"},
            )
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        media_type=upstream.headers.get("content-type", "application/json"),
    )


@router.api_route("/coach/{path:path}", methods=METHODS, include_in_schema=False)
async def coach_user(
    path: str, request: Request, db: Annotated[DbSession, Depends(get_db)]
) -> Response:
    return await _forward(request, f"/api/coach/{path}", db)


@router.api_route("/admin/coach/{path:path}", methods=METHODS, include_in_schema=False)
async def coach_admin(
    path: str, request: Request, db: Annotated[DbSession, Depends(get_db)]
) -> Response:
    """Admin routes go through the same door; the service checks the admin flag."""

    return await _forward(request, f"/api/admin/coach/{path}", db)


@router.api_route("/coach", methods=METHODS, include_in_schema=False)
async def coach_root(
    request: Request, db: Annotated[DbSession, Depends(get_db)]
) -> Response:
    return await _forward(request, "/api/coach", db)

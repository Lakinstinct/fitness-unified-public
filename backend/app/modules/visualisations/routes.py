"""The activity graphics, as SVG.

Two endpoints, both of them drawings rather than data:

``GET /visualisations/activities/{id}/route.svg``
    One activity's route. The app draws its own inline from the ``latlng`` stream
    it already fetches, so this is for the things an inline element cannot do:
    a share image, a link that opens on its own, an Open Graph card.

``GET /visualisations/map.svg``
    Every activity the user has, on one canvas. This is the picture that makes
    the feature worth having: no client can draw it without one request per
    activity, and no tile server is involved.

Both answer SVG rather than PNG on purpose. matplotlib would put numpy and a
50 MB drawing stack into the backend image for something the browser renders for
free, and SVG stays sharp on every screen and in the Capacitor webview.
"""

from __future__ import annotations

import re
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.core.db import get_db
from app.core.deps import CurrentUser
from app.modules.activities.models import Activity, ActivityStream
from app.modules.visualisations.track import poster_svg, route_geometry, route_svg

router = APIRouter(prefix="/visualisations", tags=["visualisations"])

# A colour goes into the document as an attribute, so it is a colour and nothing
# else. Anything else is refused rather than escaped: an SVG served from the API
# origin is a scriptable document, and `stroke="…" onload="…"` would be stored
# XSS with the user's own session behind it.
_HEX = re.compile(r"^#[0-9a-fA-F]{3,8}$")

# The picture changes only when an activity or one of its streams does, and both
# carry a timestamp, so it can sit in the browser cache for a while.
_CACHE = "private, max-age=300"
# Belt and braces on the document itself: no scripts, no external fetches.
_HEADERS = {
    "Cache-Control": _CACHE,
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
    "X-Content-Type-Options": "nosniff",
}


def _color(value: str) -> str:
    if not _HEX.match(value or ""):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"type": "urn:fu:error:invalid-color", "title": "invalid-color"},
        )
    return value


def _not_modified(request: Request, etag: str) -> bool:
    given = (request.headers.get("if-none-match") or "").strip()
    return bool(given) and given == etag


def _no_route() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={"type": "urn:fu:error:no-route", "title": "no-route"},
    )


def _svg(content: str, etag: str) -> Response:
    return Response(
        content=content,
        media_type="image/svg+xml",
        headers={**_HEADERS, "ETag": etag},
    )


@router.get("/activities/{activity_id}/route.svg")
def activity_route(
    activity_id: uuid.UUID,
    user: CurrentUser,
    request: Request,
    db: Annotated[DbSession, Depends(get_db)],
    color: str = Query("#111111", description="Stroke colour, #rgb or #rrggbb."),
    stroke: float = Query(2.0, ge=0.1, le=12.0),
    padding: float = Query(8.0, ge=0.0, le=64.0),
) -> Response:
    """One activity's route as an SVG document."""

    color = _color(color)

    row = db.scalar(
        select(Activity).where(Activity.id == activity_id, Activity.user_id == user.id)
    )
    if row is None or row.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"type": "urn:fu:error:not-found", "title": "not-found"},
        )

    stream = db.scalar(
        select(ActivityStream).where(
            ActivityStream.activity_id == activity_id,
            ActivityStream.stream_type == "latlng",
        )
    )
    if stream is None:
        raise _no_route()

    geometry = route_geometry(stream.values, padding=padding)
    if geometry is None:
        # A strength session, a treadmill run, or a file whose positions were all
        # unusable. The screen shows the numbers and no drawing.
        raise _no_route()

    etag = (
        f'"{int(row.updated_at.timestamp() * 1000)}-{geometry["point_count"]}'
        f'-{color}-{stroke:g}-{padding:g}"'
    )
    if _not_modified(request, etag):
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers={"ETag": etag})

    return _svg(
        route_svg(
            geometry,
            color=color,
            stroke_width=stroke,
            label=f"Route of {row.name or 'the activity'}",
        ),
        etag,
    )


@router.get("/map.svg")
def activity_map(
    user: CurrentUser,
    request: Request,
    db: Annotated[DbSession, Depends(get_db)],
    limit: int = Query(500, ge=1, le=2000, description="Most recent activities to draw."),
    alpha: float = Query(0.3, ge=0.02, le=1.0),
    stroke: float = Query(0.6, ge=0.05, le=4.0),
    color: str = Query("#111111"),
) -> Response:
    """Every activity the user has with positions, on one canvas."""

    color = _color(color)

    rows = db.execute(
        select(Activity.id, Activity.updated_at)
        .where(Activity.user_id == user.id, Activity.deleted_at.is_(None))
        .order_by(Activity.start_time.desc())
        .limit(limit)
    ).all()
    if not rows:
        raise _no_route()

    ids = [row.id for row in rows]
    streams = db.scalars(
        select(ActivityStream).where(
            ActivityStream.activity_id.in_(ids),
            ActivityStream.stream_type == "latlng",
        )
    ).all()

    document = poster_svg(
        (stream.values for stream in streams),
        alpha=alpha,
        stroke_width=stroke,
        color=color,
    )
    if document is None:
        raise _no_route()

    newest = max(row.updated_at for row in rows)
    etag = (
        f'"{int(newest.timestamp() * 1000)}-{len(ids)}-{len(streams)}'
        f'-{alpha:g}-{stroke:g}-{color}"'
    )
    if _not_modified(request, etag):
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers={"ETag": etag})

    return _svg(document, etag)

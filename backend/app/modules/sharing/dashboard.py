"""What a trainer reads of a member: the list, and one member's detail.

A port of openGym's ``api/trainers/dashboard-routes.js`` (the read half) on top of
``projections.py``. Every read here re-derives the levels from the member's own
grant, and the projection leaves a category out entirely when it is not shared, so
there is no route that takes a category as a parameter and no way to ask for one
that was not granted.

Every read also writes to the member's sharing log, folded into one line per day,
person and category: a dashboard that refreshes must not turn into a thousand
lines, and the member must still be able to see that their trainer looked.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.core.db import get_db, utcnow
from app.modules.opengym_compat.media import find_file
from app.modules.opengym_compat.routes import OpenGymState
from app.modules.sharing.dashboard_guard import access_for, note_access, require_user
from app.modules.sharing.models import ShareGrant
from app.modules.sharing.projections import HASH, custom_names, progress_photos, project, summarize
from app.modules.sharing.scopes import CATEGORY_IDS, clean_scopes
from app.modules.users.models import User

router = APIRouter(tags=["sharing"])

Db = Annotated[DbSession, Depends(get_db)]


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _state(db: DbSession, user_id: uuid.UUID) -> dict[str, Any]:
    row = db.get(OpenGymState, user_id)
    return (row.state if row and isinstance(row.state, dict) else {}) or {}


def _person(user: User) -> dict[str, Any]:
    return {"id": str(user.id), "name": user.username}


def _pr_names(state: dict[str, Any], summary: dict[str, Any], levels: dict[str, str]) -> list[dict[str, Any]]:
    """Names for the exercises a "new record" flag mentions, so a trainer sees words."""

    if levels.get("workouts") == "off":
        return []
    ids: list[str] = []
    for flag in summary.get("flags") or []:
        if flag.get("kind") == "pr":
            ids.extend(str(one) for one in flag.get("ex") or [])
    return custom_names(state, ids)


@router.get("/api/trainer/members")
def members(
    request: Request,
    db: Db,
    inactive: Annotated[int, Query(ge=2, le=60)] = 7,
) -> Any:
    user = require_user(request, db)
    if isinstance(user, JSONResponse):
        return user
    today = _today()
    grants = db.scalars(
        select(ShareGrant).where(
            ShareGrant.kind == "trainer",
            ShareGrant.grantee_id == str(user.id),
            ShareGrant.status == "active",
        )
    ).all()
    rows = []
    for grant in grants:
        member = db.get(User, grant.member_id)
        if member is None or not member.is_active or member.deleted_at is not None:
            continue
        levels, paused = access_for(db, user, grant)
        state = {} if paused else _state(db, member.id)
        summary = summarize(state, levels, today=today, inactive_days=inactive)
        looked = [c for c in ("metrics", "bodyweight") if state and levels.get(c, "off") != "off"]
        if looked:
            note_access(db, member.id, user, looked)
        rows.append(
            {
                "grantId": grant.id,
                "member": _person(member),
                "gym": None,
                "levels": levels,
                "paused": paused,
                "since": int(grant.created_at.timestamp() * 1000),
                "summary": summary,
                "exNames": _pr_names(state, summary, levels) if state else [],
            }
        )
    pending = db.scalars(
        select(ShareGrant).where(
            ShareGrant.kind == "trainer",
            ShareGrant.grantee_id == str(user.id),
            ShareGrant.status == "pending",
        )
    ).all()
    db.commit()
    return {
        "today": today,
        "members": rows,
        "requests": len(pending),
        # Gyms are phase 4.
        "leads": [],
    }


@router.get("/api/trainer/member")
def member_detail(
    request: Request,
    db: Db,
    id: Annotated[str, Query()],
    before: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Any:
    user = require_user(request, db)
    if isinstance(user, JSONResponse):
        return user
    try:
        member = db.get(User, uuid.UUID(id))
    except (ValueError, TypeError):
        member = None
    if member is None or not member.is_active or member.deleted_at is not None:
        return JSONResponse(status_code=404, content={"error": "no such member", "code": "not-found"})

    levels, paused = access_for(db, user, None, member_id=member.id)
    if not levels or all(levels.get(c, "off") == "off" for c in CATEGORY_IDS):
        return JSONResponse(
            status_code=403, content={"error": "they do not share their training with you", "code": "no-grant"}
        )

    today = _today()
    state = {} if paused else _state(db, member.id)
    page_before = before if before and len(before) == 10 else None
    projection = project(state, levels, today=today, before=page_before, limit=limit)
    shown = [c for c in projection["shared"]]
    if shown:
        note_access(db, member.id, user, shown)
    grants = db.scalars(
        select(ShareGrant).where(
            ShareGrant.member_id == member.id,
            ShareGrant.kind == "trainer",
            ShareGrant.grantee_id == str(user.id),
            ShareGrant.status == "active",
        )
    ).all()
    db.commit()
    return {
        "member": _person(member),
        "today": today,
        "levels": {c: levels.get(c, "off") for c in CATEGORY_IDS},
        "grants": [
            {
                "id": grant.id,
                "kind": grant.kind,
                "gym": None,
                "since": int(grant.created_at.timestamp() * 1000),
                "paused": paused,
            }
            for grant in grants
        ],
        **projection,
        # A trainer's own comments, suggestions and changes on this member arrive with
        # the write side (phase 2b); the keys stay so the screen's shape does not change.
        "comments": [],
        "suggestions": [],
        "changes": [],
        "pending": 0,
    }


@router.get("/api/trainer/member/photo")
def member_photo(
    request: Request,
    db: Db,
    id: Annotated[str, Query()],
    hash: Annotated[str, Query()],
) -> Any:
    """One progress photo, and the grant read again for that one file.

    The list on the member detail says which photos there are; this serves one, and it
    checks everything again rather than trusting that the caller saw the list: the grant
    still covers photos, it is not paused, the hash really is one of *this* member's
    progress photos (never a form video, a profile picture or another member's file), and
    the bytes are in the member's own media folder.
    """

    user = require_user(request, db)
    if isinstance(user, JSONResponse):
        return user
    try:
        member = db.get(User, uuid.UUID(id))
    except (ValueError, TypeError):
        member = None
    if member is None or not member.is_active or member.deleted_at is not None:
        return JSONResponse(status_code=404, content={"error": "no such member", "code": "not-found"})

    levels, paused = access_for(db, user, None, member_id=member.id)
    if not levels or all(levels.get(c, "off") == "off" for c in CATEGORY_IDS):
        return JSONResponse(
            status_code=403, content={"error": "they do not share their training with you", "code": "no-grant"}
        )
    if paused or levels.get("photos", "off") == "off":
        return JSONResponse(
            status_code=403, content={"error": "they do not share their photos with you", "code": "not-shared"}
        )
    if not isinstance(hash, str) or not HASH.match(hash):
        return JSONResponse(status_code=404, content={"error": "no such photo", "code": "no-photo"})

    state = _state(db, member.id)
    if hash not in {photo["hash"] for photo in progress_photos(state)}:
        return JSONResponse(status_code=404, content={"error": "no such photo", "code": "no-photo"})
    path = find_file(member.id, hash)
    if path is None:
        return JSONResponse(status_code=404, content={"error": "no such photo", "code": "media-missing"})

    note_access(db, member.id, user, ["photos"])
    db.commit()
    return FileResponse(
        path,
        headers={
            "ETag": f'"{hash}"',
            "Cache-Control": "private, max-age=31536000, immutable",
        },
    )

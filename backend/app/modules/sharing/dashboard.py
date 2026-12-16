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

import copy
import uuid
from datetime import date, datetime, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.core.db import get_db, utcnow
from app.modules.opengym_compat.media import find_file
from app.modules.opengym_compat.origin import origin_for
from app.modules.opengym_compat.routes import OpenGymState
from app.modules.sharing.codes import new_id
from app.modules.sharing.dashboard_guard import access_for, note_access, require_user
from app.modules.sharing.models import ShareChange, ShareGrant, ShareInbox
from app.modules.sharing.routes import _append_log
from app.modules.sharing.projections import HASH, custom_names, progress_photos, project, summarize
from app.modules.sharing.ops import (
    OP_CATEGORY,
    OpError,
    apply_ops,
    clean_ops,
    custom_copy,
    fingerprint_of,
    routine_copy,
)
from app.modules.sharing.scopes import CATEGORY_IDS, clean_scopes, rank
from app.modules.users.models import User

router = APIRouter(tags=["sharing"])

Db = Annotated[DbSession, Depends(get_db)]


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _state(db: DbSession, user_id: uuid.UUID) -> dict[str, Any]:
    row = db.get(OpenGymState, user_id)
    return (row.state if row and isinstance(row.state, dict) else {}) or {}


def write_state(db: DbSession, member_id: uuid.UUID, mutate) -> tuple[Any, dict[str, Any]]:
    """The member's document, changed the way the member's own client changes it.

    The same write ``PUT /api/data`` makes - the revision moves, the writer id changes - so
    the member's devices pick the change up as they would their own, and the stamps the
    mutation leaves decide how they merge it. Returns what ``mutate`` returned and the new
    state, so a caller can compute an inverse and a fingerprint in the same transaction.
    """

    row = db.get(OpenGymState, member_id)
    if row is None:
        row = OpenGymState(user_id=member_id, rev=0, state={})
        db.add(row)
    # A deep copy, not a shallow one: the mutation reaches into the lists inside the
    # document, and a shallow copy shares them with the value still attached to the row, so
    # SQLAlchemy would see the new state as equal to the old and write nothing.
    state = copy.deepcopy(row.state or {})
    out = mutate(state)
    row.rev = (row.rev or 0) + 1
    row.state = state
    row.wid = uuid.uuid4().hex[:16]
    db.add(row)
    return out, state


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


@router.get("/api/sharing/preview")
def sharing_preview(
    request: Request,
    db: Db,
    grant: Annotated[str, Query()],
    today: Annotated[str | None, Query()] = None,
) -> Any:
    """What one connection sees of me, as that connection sees it.

    The same projection the trainer reads, built from the same grant, with every shared
    category clamped to view: the member is looking at what the trainer sees, not at what
    the trainer may change. Nothing is written to the log for this - it is their own data,
    read by them.
    """

    user = require_user(request, db)
    if isinstance(user, JSONResponse):
        return user
    row = db.get(ShareGrant, grant)
    if row is None or row.member_id != user.id or row.status == "ended":
        return JSONResponse(status_code=404, content={"error": "no such connection", "code": "no-grant"})
    levels = clean_scopes(row.scopes, "view" if row.kind == "lead" else "apply")
    for category in CATEGORY_IDS:
        if levels.get(category, "off") != "off":
            levels[category] = "view"
    day = today if isinstance(today, str) and len(today) == 10 else _today()
    return {
        "member": _person(user),
        "today": day,
        "levels": clean_scopes(row.scopes, "view" if row.kind == "lead" else "apply"),
        **project(_state(db, user.id), levels, today=day),
        "comments": [],
        "suggestions": [],
        "changes": [],
    }


@router.post("/api/trainer/ops")
def trainer_ops(request: Request, db: Db, body: dict[str, Any] | None = None) -> Any:
    """A trainer's change to a member's training: operations, never a document.

    Applied only where the member granted "Change directly". Where they granted "Suggest",
    or only a view, nothing is written: the suggestion inbox that would carry a proposal is
    not built yet (docs/SHARING.md), and a suggestion silently applied would be exactly the
    thing the level exists to prevent.
    """

    user = require_user(request, db)
    if isinstance(user, JSONResponse):
        return user
    body = body or {}
    try:
        member = db.get(User, uuid.UUID(str(body.get("memberId") or "")))
    except (ValueError, TypeError):
        member = None
    if member is None or not member.is_active or member.deleted_at is not None:
        return JSONResponse(status_code=404, content={"error": "no such member", "code": "not-found"})

    levels, paused = access_for(db, user, None, member_id=member.id)
    if not levels or all(levels.get(c, "off") == "off" for c in CATEGORY_IDS):
        return JSONResponse(
            status_code=403, content={"error": "they do not share their training with you", "code": "no-grant"}
        )

    try:
        ops = clean_ops(body.get("ops"))
    except OpError as problem:
        return JSONResponse(status_code=problem.status, content={"error": str(problem), "code": problem.code})

    allowed: list[dict[str, Any]] = []
    proposed: list[dict[str, Any]] = []
    refused: list[dict[str, Any]] = []
    for op in ops:
        category = OP_CATEGORY[op["op"]]
        level = "off" if paused else levels.get(category, "off")
        if rank(level) >= rank("apply"):
            allowed.append(op)
        elif rank(level) >= rank("suggest"):
            proposed.append(op)
        else:
            refused.append(op)
    if not allowed and not proposed:
        return JSONResponse(
            status_code=403, content={"error": "they did not let you change that", "code": "level"}
        )

    by = {"kind": "trainer", "id": str(user.id), "name": user.username}
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)

    def mutate(state: dict[str, Any]) -> dict[str, Any]:
        records = apply_ops(state, allowed, by=by, t=now_ms)
        return {
            "records": records,
            "fp": fingerprint_of(state, [one for record in records for one in record["touched"]]),
        }

    grant = db.scalar(
        select(ShareGrant).where(
            ShareGrant.member_id == member.id,
            ShareGrant.kind == "trainer",
            ShareGrant.grantee_id == str(user.id),
            ShareGrant.status == "active",
        )
    )
    suggestion = None
    if proposed:
        # Checked now, on a copy, so a proposal the member accepts cannot fail later: what it
        # would do is worked out here and the same operations are stored for the accept.
        preview = apply_ops(copy.deepcopy(_state(db, member.id)), proposed, by=by, t=now_ms)
        suggestion = ShareInbox(
            id=new_id("i_"),
            member_id=member.id,
            at=utcnow(),
            kind="suggest",
            status="open",
            seen=False,
            by=by,
            grant_id=grant.id if grant else None,
            ops=proposed,
            summary=[record["summary"] for record in preview],
            cats=sorted({record["cat"] for record in preview}),
            message=(str(body.get("message") or "").strip()[:300] or None),
        )
        db.add(suggestion)
        _append_log(
            db,
            member.id,
            "suggest.new",
            actor=by,
            cat=(suggestion.cats or [None])[0],
            msg=", ".join(str(one.get("kind")) for one in suggestion.summary or [])[:200],
        )

    written, _ = write_state(db, member.id, mutate) if allowed else ({"records": [], "fp": {}}, None)
    cats = sorted({record["cat"] for record in written["records"]})
    change = None
    if allowed:
        change = ShareChange(
            id=new_id("ch_"),
            member_id=member.id,
            at=utcnow(),
            by=by,
            grant_id=None,
            accepted=False,
            cats=cats,
            summary=[record["summary"] for record in written["records"]],
            inverse=[one for record in written["records"] for one in record["inverse"]],
            touched=[one for record in written["records"] for one in record["touched"]],
            fp=written["fp"],
        )
        db.add(change)
        _append_log(
            db,
            member.id,
            "trainer.change",
            actor=by,
            cat=cats[0] if cats else None,
            msg=", ".join(
                " ".join(str(part) for part in (one.get("kind"), one.get("name") or one.get("d") or "") if part)
                for one in change.summary or []
            )[:200],
        )
    db.commit()
    return {
        "ok": True,
        "applied": len(allowed),
        "suggested": len(proposed),
        "refused": len(refused),
        "changeId": change.id if change else None,
        "suggestionId": suggestion.id if suggestion else None,
        "categories": cats,
    }


@router.post("/api/trainer/assign")
def trainer_assign(request: Request, db: Db, body: dict[str, Any] | None = None) -> Any:
    """One of the trainer's own routines, copied into one to fifty members' plans.

    The routine is the trainer's own, taken from their document; the custom exercises it
    needs travel with it (without their media), and the copy carries an origin naming the
    trainer, their routine and this server. Applied where a member granted "Change
    directly", proposed where they granted "Suggest", and skipped - with the reason - for
    everyone else. A name is only ever returned for a member this trainer may see: an id
    list must not turn into a phone book.
    """

    user = require_user(request, db)
    if isinstance(user, JSONResponse):
        return user
    if not user.is_trainer:
        return JSONResponse(status_code=403, content={"error": "you cannot invite members here", "code": "not-trainer"})
    body = body or {}
    ids = [str(one) for one in (body.get("memberIds") or []) if one]
    if not ids or len(ids) > 50:
        return JSONResponse(status_code=400, content={"error": "one to 50 members", "code": "members"})
    own = _state(db, user.id)
    source = next(
        (one for one in (own.get("routines") or []) if isinstance(one, dict) and str(one.get("id")) == str(body.get("routineId"))),
        None,
    )
    if source is None:
        return JSONResponse(status_code=404, content={"error": "no such routine of yours", "code": "no-routine"})
    day = body.get("day")
    if day in (None, ""):
        day = None
    else:
        try:
            day = int(day)
        except (TypeError, ValueError):
            return JSONResponse(status_code=400, content={"error": "day is 0 (Sunday) to 6", "code": "day"})
        if not 0 <= day <= 6:
            return JSONResponse(status_code=400, content={"error": "day is 0 (Sunday) to 6", "code": "day"})
    try:
        routine = routine_copy(source)
    except OpError as problem:
        return JSONResponse(status_code=problem.status, content={"error": str(problem), "code": problem.code})

    needed = {str(entry.get("id")) for entry in routine["ex"]}
    customs = [custom_copy(one) for one in (own.get("customEx") or []) if isinstance(one, dict) and str(one.get("id")) in needed]
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    origin = origin_for(
        kind="trainer",
        identifier=str(user.id),
        source_id=str(source.get("id")),
        version=1 if source.get("_ts") else None,
        by=user.username,
        server=str(request.base_url).rstrip("/"),
        now=now_ms,
    )
    ops: list[dict[str, Any]] = [
        *({"op": "custom.put", "exercise": exercise} for exercise in customs),
        {"op": "routine.put", "routine": routine, "origin": origin},
        *([{"op": "week.add", "day": day}] if day is not None else []),
    ]
    by = {"kind": "trainer", "id": str(user.id), "name": user.username}
    message = str(body.get("message") or "").strip()[:300] or None

    results: list[dict[str, Any]] = []
    for member_id in dict.fromkeys(ids):
        try:
            member = db.get(User, uuid.UUID(member_id))
        except (ValueError, TypeError):
            member = None
        if member is None or not member.is_active or member.deleted_at is not None:
            results.append({"memberId": member_id, "name": "", "outcome": "skipped", "reason": "not-shared"})
            continue
        levels, paused = access_for(db, user, None, member_id=member.id)
        level = "off" if paused else levels.get("plans", "off")
        name = member.username if any(value != "off" for value in levels.values()) else ""
        if rank(level) >= rank("apply"):
            def mutate(state: dict[str, Any], member_id: uuid.UUID = member.id) -> dict[str, Any]:
                records = apply_ops(state, [dict(one) for one in ops], by=by, t=now_ms)
                return {
                    "records": records,
                    "fp": fingerprint_of(state, [touched for record in records for touched in record["touched"]]),
                }

            written, _ = write_state(db, member.id, mutate)
            cats = sorted({record["cat"] for record in written["records"]})
            change = ShareChange(
                id=new_id("ch_"),
                member_id=member.id,
                at=utcnow(),
                by=by,
                grant_id=None,
                accepted=False,
                cats=cats,
                summary=[record["summary"] for record in written["records"]],
                inverse=[one for record in written["records"] for one in record["inverse"]],
                touched=[one for record in written["records"] for one in record["touched"]],
                fp=written["fp"],
            )
            db.add(change)
            if message:
                db.add(
                    ShareInbox(
                        id=new_id("i_"),
                        member_id=member.id,
                        at=utcnow(),
                        kind="comment",
                        status="open",
                        seen=False,
                        by=by,
                        text=message,
                        about=routine["name"],
                    )
                )
            _append_log(db, member.id, "trainer.change", actor=by, cat="plans", msg=routine["name"][:200])
            results.append({"memberId": member_id, "name": name, "outcome": "applied", "changeId": change.id})
        elif rank(level) >= rank("suggest"):
            preview = apply_ops(copy.deepcopy(_state(db, member.id)), [dict(one) for one in ops], by=by, t=now_ms)
            suggestion = ShareInbox(
                id=new_id("i_"),
                member_id=member.id,
                at=utcnow(),
                kind="suggest",
                status="open",
                seen=False,
                by=by,
                grant_id=None,
                ops=ops,
                summary=[record["summary"] for record in preview],
                cats=sorted({record["cat"] for record in preview}),
                message=message,
            )
            db.add(suggestion)
            _append_log(db, member.id, "suggest.new", actor=by, cat="plans", msg=routine["name"][:200])
            results.append({"memberId": member_id, "name": name, "outcome": "suggested", "suggestionId": suggestion.id})
        else:
            results.append({"memberId": member_id, "name": name, "outcome": "skipped", "reason": "level" if levels else "not-shared"})
    db.commit()
    return {
        "ok": True,
        "results": results,
        "applied": sum(1 for one in results if one["outcome"] == "applied"),
        "suggested": sum(1 for one in results if one["outcome"] == "suggested"),
        "skipped": sum(1 for one in results if one["outcome"] == "skipped"),
    }


@router.post("/api/trainer/comment")
def trainer_comment(request: Request, db: Db, body: dict[str, Any] | None = None) -> Any:
    """A trainer's note on one of the member's workouts, into their inbox.

    Needs the workouts category shared at view or above; nothing about the member is written,
    only a line they can read and dismiss.
    """

    user = require_user(request, db)
    if isinstance(user, JSONResponse):
        return user
    body = body or {}
    try:
        member = db.get(User, uuid.UUID(str(body.get("memberId") or "")))
    except (ValueError, TypeError):
        member = None
    if member is None or not member.is_active or member.deleted_at is not None:
        return JSONResponse(status_code=404, content={"error": "no such member", "code": "not-found"})

    levels, paused = access_for(db, user, None, member_id=member.id)
    if not levels or all(levels.get(c, "off") == "off" for c in CATEGORY_IDS):
        return JSONResponse(
            status_code=403, content={"error": "they do not share their training with you", "code": "no-grant"}
        )
    # A comment needs workouts shared at view or above (upstream's permissions.js: there is no
    # "comment" level; commenting is the smallest thing a shared category allows).
    if paused or rank(levels.get("workouts", "off")) < rank("view"):
        return JSONResponse(
            status_code=403, content={"error": "they do not share workouts with you", "code": "level"}
        )

    text = str(body.get("text") or "").strip()[:1000]
    if not text:
        return JSONResponse(status_code=400, content={"error": "say something first", "code": "empty"})
    workout_id = str(body.get("workoutId") or "")
    workout = next(
        (
            one
            for one in (_state(db, member.id).get("workouts") or [])
            if isinstance(one, dict)
            and str(one.get("id") if one.get("id") is not None else f"{one.get('d')}|{one.get('start')}") == workout_id
        ),
        None,
    )
    if workout is None:
        return JSONResponse(status_code=404, content={"error": "no such workout", "code": "no-workout"})

    by = {"kind": "trainer", "id": str(user.id), "name": user.username}
    item = ShareInbox(
        id=new_id("i_"),
        member_id=member.id,
        at=utcnow(),
        kind="comment",
        status="open",
        seen=False,
        by=by,
        grant_id=None,
        text=text,
        workout_id=workout_id,
        workout={"d": workout.get("d"), "name": str(workout.get("name") or "")[:80]},
    )
    db.add(item)
    _append_log(db, member.id, "trainer.comment", actor=by, cat="workouts")
    db.commit()
    return {"ok": True, "id": item.id}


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

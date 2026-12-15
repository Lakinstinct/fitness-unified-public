"""Who a trainer may read, and how the member finds out that they did.

Kept apart from the routes so the rule has one home: a trainer reads a member only
while an active grant of theirs covers the category, and every read is written to
the member's own log.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.core.db import utcnow
from app.modules.sharing.codes import new_id
from app.modules.sharing.models import ShareGrant, ShareLogEntry
from app.modules.sharing.routes import _paused, _require
from app.modules.sharing.scopes import clean_scopes
from app.modules.users.models import User


def require_user(request: Request, db: DbSession) -> User | JSONResponse:
    return _require(request, db)


def access_for(
    db: DbSession,
    trainer: User,
    grant: ShareGrant | None,
    *,
    member_id: uuid.UUID | None = None,
) -> tuple[dict[str, str], str | None]:
    """The levels this trainer may read, and why the grant is paused if it is.

    An empty map means nothing at all is shared, and the caller refuses. A paused
    grant reads nothing: pausing is checked here rather than trusted from the row.
    """

    if grant is None and member_id is not None:
        grant = db.scalar(
            select(ShareGrant).where(
                ShareGrant.member_id == member_id,
                ShareGrant.kind == "trainer",
                ShareGrant.grantee_id == str(trainer.id),
                ShareGrant.status == "active",
            )
        )
    if grant is None or grant.status != "active":
        return ({}, None)
    paused = _paused(grant, trainer)
    if paused:
        return ({}, paused)
    return (clean_scopes(grant.scopes), None)


def note_access(db: DbSession, member_id: uuid.UUID, trainer: User, categories: list[str]) -> None:
    """One line per day, person and category, however many times they look.

    The member has to be able to see that their trainer looked; a dashboard that
    polls must not fill their log with the same sentence.
    """

    today = datetime.now(timezone.utc).date().isoformat()
    actor_id = str(trainer.id)
    for category in categories:
        rows = db.scalars(
            select(ShareLogEntry).where(
                ShareLogEntry.member_id == member_id,
                ShareLogEntry.ev == "access",
                ShareLogEntry.day == today,
                ShareLogEntry.cat == category,
            )
        ).all()
        hit = None
        for row in rows:
            if isinstance(row.actor, dict) and row.actor.get("id") == actor_id:
                hit = row
                break
        if hit is not None:
            hit.n = (hit.n or 1) + 1
            hit.last = utcnow()
            db.add(hit)
        else:
            db.add(
                ShareLogEntry(
                    id=new_id("l_"),
                    member_id=member_id,
                    at=utcnow(),
                    ev="access",
                    actor={"kind": "trainer", "id": actor_id, "name": trainer.username},
                    cat=category,
                    day=today,
                    n=1,
                    last=utcnow(),
                )
            )

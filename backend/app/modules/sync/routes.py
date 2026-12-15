"""Delta sync for an offline-first client.

``GET /sync/changes?since=<iso8601>`` returns every syncable row that changed
after that instant, including rows deleted since, so a phone can reconcile
without paging each entity. Each item names its entity, id, ``updated_at`` and
``deleted_at``; the client stores the returned ``next_since`` for the following
call.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.core.db import get_db, utcnow
from app.core.deps import CurrentUser
from app.modules.activities.models import Activity
from app.modules.training.models import Routine, RoutineDay, RoutineExercise, WorkoutSession, WorkoutSet

router = APIRouter(prefix="/sync", tags=["sync"])


@router.get("/changes")
def changes(
    user: CurrentUser,
    db: Annotated[DbSession, Depends(get_db)],
    since: Annotated[datetime | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 500,
) -> dict:
    """Everything that changed since ``since``, newest first."""

    started = utcnow()
    cutoff = since
    items: list[dict] = []

    def collect(entity: str, rows) -> None:
        for row in rows:
            items.append(
                {
                    "entity": entity,
                    "id": str(row.id),
                    "updated_at": row.updated_at.isoformat(),
                    "deleted_at": row.deleted_at.isoformat() if row.deleted_at else None,
                }
            )

    session_stmt = select(WorkoutSession).where(WorkoutSession.user_id == user.id)
    set_stmt = select(WorkoutSet).join(WorkoutSession, WorkoutSet.session_id == WorkoutSession.id).where(
        WorkoutSession.user_id == user.id
    )
    routine_stmt = select(Routine).where(Routine.user_id == user.id)
    day_stmt = select(RoutineDay).join(Routine, RoutineDay.routine_id == Routine.id).where(
        Routine.user_id == user.id
    )
    routine_ex_stmt = (
        select(RoutineExercise)
        .join(RoutineDay, RoutineExercise.routine_day_id == RoutineDay.id)
        .join(Routine, RoutineDay.routine_id == Routine.id)
        .where(Routine.user_id == user.id)
    )
    activity_stmt = select(Activity).where(Activity.user_id == user.id)

    for entity, stmt, column in (
        ("workout_session", session_stmt, WorkoutSession.updated_at),
        ("workout_set", set_stmt, WorkoutSet.updated_at),
        ("routine", routine_stmt, Routine.updated_at),
        ("routine_day", day_stmt, RoutineDay.updated_at),
        ("routine_exercise", routine_ex_stmt, RoutineExercise.updated_at),
        ("activity", activity_stmt, Activity.updated_at),
    ):
        if cutoff is not None:
            stmt = stmt.where(column > cutoff)
        rows = db.scalars(stmt.order_by(column).limit(limit)).all()
        collect(entity, rows)

    items.sort(key=lambda item: item["updated_at"])
    return {
        "since": cutoff.isoformat() if cutoff else None,
        "next_since": started.isoformat(),
        "count": len(items),
        "items": items[:limit],
    }

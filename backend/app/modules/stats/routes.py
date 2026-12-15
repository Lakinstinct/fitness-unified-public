"""One set of totals over both kinds of training.

The app keeps two records that can describe the same workout: an activity (from a
file or the phone's recorder) and a logged session. A strength file imported from
the watch that recorded a session already logged here is the same workout twice,
and the user links the two. This endpoint is the only place that adds them up, and
it counts a linked pair once:

- time and distance come from activities, because that is where they are measured;
- volume and sets come from sessions, linked or not, because a file rarely has them;
- a workout count counts an activity once, and counts a session only when no
  activity is linked to it.

Unlinked sessions and unlinked activities are both counted, because nothing says
they are the same workout, and guessing by time would delete the user's record of
one of them (see docs/ARCHITECTURE.md).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from app.core.db import get_db
from app.core.deps import CurrentUser
from app.modules.activities.models import Activity
from app.modules.training.models import WorkoutSession, WorkoutSet

router = APIRouter(tags=["stats"])

Db = Annotated[DbSession, Depends(get_db)]


class Totals(BaseModel):
    workouts: int
    activities: int
    sessions: int
    linked_pairs: int
    distance_m: Decimal
    moving_time_s: Decimal
    volume_kg: Decimal
    sets: int


class TypeRow(BaseModel):
    activity_type: str
    activities: int
    distance_m: Decimal
    moving_time_s: Decimal


class Summary(BaseModel):
    since: datetime
    until: datetime
    totals: Totals
    by_type: list[TypeRow]


@router.get("/stats/summary", response_model=Summary)
def summary(
    db: Db,
    user: CurrentUser,
    days: Annotated[int, Query(ge=1, le=3650)] = 30,
) -> Any:
    until = datetime.now(timezone.utc)
    since = until - timedelta(days=days)

    window = (
        Activity.user_id == user.id,
        Activity.deleted_at.is_(None),
        Activity.start_time >= since,
    )
    activity_rows = db.execute(
        select(
            Activity.activity_type,
            func.count(Activity.id),
            func.coalesce(func.sum(Activity.distance_m), 0),
            func.coalesce(func.sum(Activity.total_elapsed_time_s), 0),
        )
        .where(*window)
        .group_by(Activity.activity_type)
    ).all()

    activities = sum(int(row[1]) for row in activity_rows)
    distance = sum((row[2] or Decimal(0)) for row in activity_rows)
    moving = sum((row[3] or Decimal(0)) for row in activity_rows)

    session_window = (
        WorkoutSession.user_id == user.id,
        WorkoutSession.deleted_at.is_(None),
        WorkoutSession.started_at >= since,
    )
    sessions, volume, sets, linked = db.execute(
        select(
            func.count(WorkoutSession.id),
            func.coalesce(func.sum(WorkoutSession.total_volume_kg), 0),
            func.coalesce(
                select(func.count(WorkoutSet.id))
                .where(
                    WorkoutSet.session_id.in_(
                        select(WorkoutSession.id).where(*session_window)
                    ),
                    WorkoutSet.deleted_at.is_(None),
                )
                .scalar_subquery(),
                0,
            ),
            func.count(Activity.id),
        )
        .select_from(WorkoutSession)
        .outerjoin(Activity, Activity.session_id == WorkoutSession.id)
        .where(*session_window)
    ).one()

    by_type = [
        TypeRow(
            activity_type=row[0] or "other",
            activities=int(row[1]),
            distance_m=row[2] or Decimal(0),
            moving_time_s=row[3] or Decimal(0),
        )
        for row in activity_rows
    ]
    by_type.sort(key=lambda r: r.activities, reverse=True)

    return Summary(
        since=since,
        until=until,
        totals=Totals(
            # A linked pair is one workout: the activity carries it, and the session
            # linked to it is not added again.
            workouts=activities + int(sessions) - int(linked),
            activities=activities,
            sessions=int(sessions),
            linked_pairs=int(linked),
            distance_m=distance,
            moving_time_s=moving,
            volume_kg=volume or Decimal(0),
            sets=int(sets),
        ),
        by_type=by_type,
    )

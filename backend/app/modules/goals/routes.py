"""Goals: the targets, and how the current period is going against them."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from app.core.db import get_db
from app.core.deps import CurrentUser
from app.modules.activities.models import Activity
from app.modules.goals.models import Goal

router = APIRouter(tags=["goals"])

METRICS = {"distance", "duration", "count", "elevation"}
PERIODS = {"week", "month", "year"}


class GoalIn(BaseModel):
    metric: str = Field(pattern="^(distance|duration|count|elevation)$")
    period: str = Field(default="week", pattern="^(week|month|year)$")
    target: Decimal = Field(gt=0)
    activity_type: str | None = Field(default=None, max_length=32)
    is_active: bool = True


class GoalPatch(BaseModel):
    metric: str | None = Field(default=None, pattern="^(distance|duration|count|elevation)$")
    period: str | None = Field(default=None, pattern="^(week|month|year)$")
    target: Decimal | None = Field(default=None, gt=0)
    activity_type: str | None = Field(default=None, max_length=32)
    is_active: bool | None = None


def _window(period: str, today: date, week_start: str = "monday") -> tuple[datetime, datetime]:
    """The current period as [start, end), in UTC."""

    if period == "week":
        offset = today.weekday() if week_start == "monday" else (today.weekday() + 1) % 7
        start = today - timedelta(days=offset)
        end = start + timedelta(days=7)
    elif period == "month":
        start = today.replace(day=1)
        end = (start + timedelta(days=32)).replace(day=1)
    else:
        start = today.replace(month=1, day=1)
        end = start.replace(year=start.year + 1)
    return (
        datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc),
        datetime.combine(end, datetime.min.time(), tzinfo=timezone.utc),
    )


def _progress(db: DbSession, user, goal: Goal) -> dict[str, Any]:
    start, end = _window(goal.period, datetime.now(timezone.utc).date(), user.week_start)
    query = select(
        func.count(Activity.id),
        func.coalesce(func.sum(Activity.distance_m), 0),
        func.coalesce(func.sum(Activity.total_elapsed_time_s), 0),
        func.coalesce(func.sum(Activity.elevation_gain_m), 0),
    ).where(
        Activity.user_id == user.id,
        Activity.deleted_at.is_(None),
        Activity.start_time >= start,
        Activity.start_time < end,
    )
    if goal.activity_type:
        query = query.where(Activity.activity_type == goal.activity_type)
    count, distance, duration, elevation = db.execute(query).one()
    value = {
        "count": float(count or 0),
        "distance": float(distance or 0),
        "duration": float(duration or 0),
        "elevation": float(elevation or 0),
    }[goal.metric]
    target = float(goal.target)
    return {
        "value": round(value, 2),
        "target": target,
        "percent": round(min(1.0, value / target) if target else 0.0, 4),
        "from": start.isoformat(),
        "to": end.isoformat(),
    }


def _out(db: DbSession, user, goal: Goal) -> dict[str, Any]:
    return {
        "id": str(goal.id),
        "metric": goal.metric,
        "period": goal.period,
        "target": float(goal.target),
        "activity_type": goal.activity_type,
        "is_active": goal.is_active,
        "progress": _progress(db, user, goal),
    }


def _one(db: DbSession, user_id: uuid.UUID, goal_id: uuid.UUID) -> Goal:
    row = db.get(Goal, goal_id)
    if row is None or row.deleted_at is not None or row.user_id != user_id:
        raise HTTPException(status_code=404, detail={"type": "urn:fu:error:goal-not-found"})
    return row


@router.get("/goals")
def list_goals(user: CurrentUser, db: Annotated[DbSession, Depends(get_db)]) -> dict[str, Any]:
    rows = db.scalars(
        select(Goal).where(Goal.user_id == user.id, Goal.deleted_at.is_(None)).order_by(Goal.created_at)
    ).all()
    return {"items": [_out(db, user, row) for row in rows]}


@router.post("/goals", status_code=status.HTTP_201_CREATED)
def create_goal(
    payload: GoalIn, user: CurrentUser, db: Annotated[DbSession, Depends(get_db)]
) -> dict[str, Any]:
    row = Goal(user_id=user.id, **payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return _out(db, user, row)


@router.patch("/goals/{goal_id}")
def update_goal(
    goal_id: uuid.UUID,
    payload: GoalPatch,
    user: CurrentUser,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    row = _one(db, user.id, goal_id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(row, key, value)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _out(db, user, row)


@router.delete("/goals/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_goal(
    goal_id: uuid.UUID, user: CurrentUser, db: Annotated[DbSession, Depends(get_db)]
) -> Response:
    row = _one(db, user.id, goal_id)
    row.deleted_at = func.now()
    db.add(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

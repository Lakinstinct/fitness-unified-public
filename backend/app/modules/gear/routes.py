"""Gear: list it, add it, retire it, and see how far it has gone.

The distance on a piece of gear is not stored, it is counted: the activities
attributed to it, summed. That way an activity that is edited, deleted or imported
later never leaves a gear total wrong.
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from app.core.db import get_db
from app.core.deps import CurrentUser
from app.modules.activities.models import Activity
from app.modules.gear.models import ActivityGear, Gear

router = APIRouter(tags=["gear"])

KINDS = {"shoes", "bike", "other"}


class GearIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    kind: str = Field(default="other", pattern="^(shoes|bike|other)$")
    brand: str | None = Field(default=None, max_length=80)
    model: str | None = Field(default=None, max_length=80)
    purchased_on: date | None = None
    retired_on: date | None = None
    expected_distance_m: Decimal | None = Field(default=None, ge=0)
    initial_distance_m: Decimal = Field(default=Decimal(0), ge=0)
    notes: str | None = None
    is_default: bool = False


class GearPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    kind: str | None = Field(default=None, pattern="^(shoes|bike|other)$")
    brand: str | None = Field(default=None, max_length=80)
    model: str | None = Field(default=None, max_length=80)
    purchased_on: date | None = None
    retired_on: date | None = None
    expected_distance_m: Decimal | None = Field(default=None, ge=0)
    initial_distance_m: Decimal | None = Field(default=None, ge=0)
    notes: str | None = None
    is_default: bool | None = None


class AssignIn(BaseModel):
    activity_id: uuid.UUID


def _out(row: Gear, distance_m: float) -> dict[str, Any]:
    expected = float(row.expected_distance_m) if row.expected_distance_m is not None else None
    total = float(row.initial_distance_m or 0) + distance_m
    return {
        "id": str(row.id),
        "name": row.name,
        "kind": row.kind,
        "brand": row.brand,
        "model": row.model,
        "purchased_on": row.purchased_on.isoformat() if row.purchased_on else None,
        "retired_on": row.retired_on.isoformat() if row.retired_on else None,
        "expected_distance_m": expected,
        "initial_distance_m": float(row.initial_distance_m or 0),
        "distance_m": round(distance_m, 2),
        "total_distance_m": round(total, 2),
        # How much of what it was bought for is used, which is the question the
        # screen exists to answer.
        "wear": round(min(1.0, total / expected), 4) if expected else None,
        "notes": row.notes,
        "is_default": row.is_default,
    }


def _distances(db: DbSession, user_id: uuid.UUID) -> dict[uuid.UUID, float]:
    rows = db.execute(
        select(ActivityGear.gear_id, func.coalesce(func.sum(Activity.distance_m), 0))
        .join(Activity, Activity.id == ActivityGear.activity_id)
        .where(Activity.user_id == user_id, Activity.deleted_at.is_(None))
        .group_by(ActivityGear.gear_id)
    ).all()
    return {gear_id: float(total or 0) for gear_id, total in rows}


def _one(db: DbSession, user_id: uuid.UUID, gear_id: uuid.UUID) -> Gear:
    row = db.get(Gear, gear_id)
    if row is None or row.deleted_at is not None or row.user_id != user_id:
        raise HTTPException(status_code=404, detail={"type": "urn:fu:error:gear-not-found"})
    return row


@router.get("/gear")
def list_gear(user: CurrentUser, db: Annotated[DbSession, Depends(get_db)]) -> dict[str, Any]:
    rows = db.scalars(
        select(Gear).where(Gear.user_id == user.id, Gear.deleted_at.is_(None)).order_by(Gear.name)
    ).all()
    distances = _distances(db, user.id)
    return {"items": [_out(row, distances.get(row.id, 0.0)) for row in rows]}


@router.post("/gear", status_code=status.HTTP_201_CREATED)
def create_gear(
    payload: GearIn, user: CurrentUser, db: Annotated[DbSession, Depends(get_db)]
) -> dict[str, Any]:
    row = Gear(user_id=user.id, **payload.model_dump())
    if row.is_default:
        _clear_default(db, user.id)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _out(row, 0.0)


@router.get("/gear/{gear_id}")
def get_gear(
    gear_id: uuid.UUID, user: CurrentUser, db: Annotated[DbSession, Depends(get_db)]
) -> dict[str, Any]:
    row = _one(db, user.id, gear_id)
    return _out(row, _distances(db, user.id).get(row.id, 0.0))


@router.patch("/gear/{gear_id}")
def update_gear(
    gear_id: uuid.UUID,
    payload: GearPatch,
    user: CurrentUser,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    row = _one(db, user.id, gear_id)
    changes = payload.model_dump(exclude_unset=True)
    if changes.get("is_default"):
        _clear_default(db, user.id)
    for key, value in changes.items():
        setattr(row, key, value)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _out(row, _distances(db, user.id).get(row.id, 0.0))


@router.delete("/gear/{gear_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_gear(
    gear_id: uuid.UUID, user: CurrentUser, db: Annotated[DbSession, Depends(get_db)]
) -> Response:
    row = _one(db, user.id, gear_id)
    row.deleted_at = func.now()
    db.add(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/gear/{gear_id}/assign")
def assign(
    gear_id: uuid.UUID,
    payload: AssignIn,
    user: CurrentUser,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """Attribute an activity to this gear. Assigning again replaces the pair."""

    row = _one(db, user.id, gear_id)
    activity = db.get(Activity, payload.activity_id)
    if activity is None or activity.user_id != user.id or activity.deleted_at is not None:
        raise HTTPException(status_code=404, detail={"type": "urn:fu:error:activity-not-found"})
    existing = db.get(ActivityGear, {"activity_id": activity.id, "gear_id": row.id})
    if existing is None:
        db.add(ActivityGear(activity_id=activity.id, gear_id=row.id))
        db.commit()
    return _out(row, _distances(db, user.id).get(row.id, 0.0))


@router.delete("/gear/{gear_id}/assign/{activity_id}", status_code=status.HTTP_204_NO_CONTENT)
def unassign(
    gear_id: uuid.UUID,
    activity_id: uuid.UUID,
    user: CurrentUser,
    db: Annotated[DbSession, Depends(get_db)],
) -> Response:
    row = _one(db, user.id, gear_id)
    link = db.get(ActivityGear, {"activity_id": activity_id, "gear_id": row.id})
    if link is not None:
        db.delete(link)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _clear_default(db: DbSession, user_id: uuid.UUID) -> None:
    for other in db.scalars(
        select(Gear).where(Gear.user_id == user_id, Gear.is_default.is_(True))
    ).all():
        other.is_default = False
        db.add(other)

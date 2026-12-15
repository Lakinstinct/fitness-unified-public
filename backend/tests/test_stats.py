"""The merged totals count a linked activity/session pair once."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.db import get_engine
from app.modules.activities.models import Activity
from app.modules.training.models import WorkoutSession, WorkoutSet
from tests.conftest import register, web_login


def seed(catalogue) -> str:
    """Two workouts: a linked pair, and a session on its own."""

    from sqlalchemy import select

    from app.modules.users.models import User

    with Session(get_engine()) as db:
        user_id = db.execute(select(User.id)).scalar_one()
        started = datetime.now(timezone.utc) - timedelta(days=1)

        linked = WorkoutSession(
            user_id=user_id,
            name="Squat day",
            started_at=started,
            ended_at=started + timedelta(hours=1),
            total_volume_kg=Decimal("1200.00"),
        )
        alone = WorkoutSession(
            user_id=user_id,
            name="Bench day",
            started_at=started - timedelta(days=2),
            ended_at=started - timedelta(days=2) + timedelta(hours=1),
            total_volume_kg=Decimal("800.00"),
        )
        db.add_all([linked, alone])
        db.flush()

        for session, exercise in ((linked, "0003"), (alone, "0001")):
            db.add(
                WorkoutSet(
                    session_id=session.id,
                    exercise_id=exercise,
                    position=0,
                    weight_kg=Decimal("100.00"),
                    reps=5,
                )
            )

        db.add(
            Activity(
                user_id=user_id,
                name="Squat day",
                activity_type="strength_training",
                source="fit",
                start_time=started,
                end_time=started + timedelta(hours=1),
                total_elapsed_time_s=Decimal("3600.00"),
                session_id=linked.id,
                media=[],
            )
        )
        db.commit()
    return "seeded"


def test_a_linked_pair_counts_as_one_workout(client, catalogue):
    register(client)
    token = web_login(client)
    seed(catalogue)

    response = client.get(
        "/api/v1/stats/summary?days=30", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200, response.text
    totals = response.json()["totals"]

    # Two records, two workouts: the linked activity stands in for its session.
    assert totals["activities"] == 1
    assert totals["sessions"] == 2
    assert totals["linked_pairs"] == 1
    assert totals["workouts"] == 2
    # Time comes from the activity; volume and sets come from both sessions.
    assert Decimal(str(totals["moving_time_s"])) == Decimal("3600.00")
    assert Decimal(str(totals["volume_kg"])) == Decimal("2000.00")
    assert totals["sets"] == 2


def test_an_unlinked_session_and_activity_both_count(client, catalogue):
    register(client)
    token = web_login(client)
    seed(catalogue)

    from sqlalchemy import select

    from app.modules.users.models import User

    with Session(get_engine()) as db:
        user_id = db.execute(select(User.id)).scalar_one()
        db.add(
            Activity(
                user_id=user_id,
                name="Evening run",
                activity_type="running",
                source="gpx",
                start_time=datetime.now(timezone.utc) - timedelta(days=3),
                distance_m=Decimal("5000.00"),
                total_elapsed_time_s=Decimal("1800.00"),
                media=[],
            )
        )
        db.commit()

    response = client.get(
        "/api/v1/stats/summary?days=30", headers={"Authorization": f"Bearer {token}"}
    )
    totals = response.json()["totals"]
    # Nothing links the run to either session, so it is its own workout.
    assert totals["workouts"] == 3
    assert totals["linked_pairs"] == 1
    assert Decimal(str(totals["distance_m"])) == Decimal("5000.00")


def test_the_window_leaves_old_workouts_out(client, catalogue):
    register(client)
    token = web_login(client)
    seed(catalogue)

    response = client.get(
        "/api/v1/stats/summary?days=2", headers={"Authorization": f"Bearer {token}"}
    )
    totals = response.json()["totals"]
    assert totals["activities"] == 1
    assert totals["sessions"] == 1
    assert totals["workouts"] == 1

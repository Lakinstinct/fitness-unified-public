"""Test harness: a real PostgreSQL database, migrated with Alembic.

Set ``FU_TEST_DATABASE_URL`` to point at a throwaway database. The default is
the one the docker-compose file exposes, so ``docker compose up db`` then
``pytest`` is enough on a developer machine.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

DEFAULT_URL = "postgresql+psycopg://fitness:fitness@localhost:5433/fitness_test"
URL = os.environ.setdefault("FU_TEST_DATABASE_URL", DEFAULT_URL)
os.environ["FU_DATABASE_URL"] = URL
os.environ["FU_DATA_DIR"] = "/tmp/fitness-unified-test-data"

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> None:
    """Bring the test database to head once per session."""

    from sqlalchemy import create_engine, text

    engine = create_engine(URL, isolation_level="AUTOCOMMIT")
    with engine.connect() as connection:
        # A clean slate for every session, so a failed run cannot poison the next.
        connection.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    engine.dispose()

    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND,
        env={**os.environ},
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"alembic upgrade failed:\n{result.stdout}\n{result.stderr}")


@pytest.fixture()
def client(migrated_database):
    """A test client on an empty database."""

    from sqlalchemy import text

    from app.core.db import get_engine
    from app.main import app
    from fastapi.testclient import TestClient

    engine = get_engine()
    with engine.begin() as connection:
        connection.execute(
            text(
                "TRUNCATE users, sessions, devices, api_keys, exercises, routines, routine_days, "
                "routine_exercises, workout_sessions, workout_sets, activities, activity_laps, "
                "activity_streams, activity_sets, activity_exercise_titles, activity_workout_steps, "
                "import_jobs, opengym_states, opengym_invites, opengym_audit, geocode_places "
                "RESTART IDENTITY CASCADE"
            )
        )
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def catalogue(client):
    """A small slice of the catalogue, the exercises the fixtures lift."""

    from sqlalchemy.orm import Session

    from app.core.db import get_engine
    from app.modules.exercises.models import Exercise

    rows = [
        ("0001", "Bench Press", "chest", "barbell"),
        ("0002", "Barbell Curl", "upper arms", "barbell"),
        ("0003", "Back Squat", "upper legs", "barbell"),
        ("0004", "Pull-up", "back", "body weight"),
    ]
    with Session(get_engine()) as session:
        for exercise_id, name, body_part, equipment in rows:
            session.merge(
                Exercise(
                    id=exercise_id,
                    name=name,
                    body_part=body_part,
                    equipment=equipment,
                    secondary_muscles=[],
                    instructions=[],
                    is_custom=False,
                    source="exercisedb",
                )
            )
        session.commit()
    return rows


def register(client, username: str = "lakshan", password: str = "correct-horse-9") -> dict:
    """Register an account and return the payload."""

    response = client.post(
        "/api/v1/auth/register", json={"username": username, "password": password}
    )
    assert response.status_code == 201, response.text
    return response.json()


def web_login(client, username: str = "lakshan", password: str = "correct-horse-9") -> str:
    """Sign in as a browser and return the access token."""

    response = client.post(
        "/api/v1/auth/login",
        data={"username": username, "password": password},
        headers={"X-Client-Type": "web", "Origin": "http://localhost:5173"},
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]

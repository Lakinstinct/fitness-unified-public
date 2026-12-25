"""What a trainer can read of a member, and what they cannot."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_engine
from app.modules.opengym_compat.routes import OpenGymState
from app.modules.sharing import routes as sharing_routes
from app.modules.users.models import User
from tests.conftest import register, web_login

PROFILE = {
    "unit": "kg",
    "weekStart": "mon",
    "workouts": [
        {
            "d": "2026-12-15",
            "start": 1_000,
            "end": 3_601_000,
            "name": "Squat day",
            "entries": [{"id": "0003", "sets": [{"w": 100, "r": 5, "done": True}]}],
            "prs": ["0003"],
        },
        {
            "d": "2026-12-13",
            "start": 1_000,
            "end": 2_401_000,
            "name": "Bench day",
            "entries": [{"id": "0001", "sets": [{"w": 80, "r": 5, "done": True}]}],
            "note": "felt heavy",
        },
    ],
    "bodyweight": [{"d": "2026-11-20", "w": 80}, {"d": "2026-12-14", "w": 78.5}],
    "measurements": [{"d": "2026-12-01", "chest": 102, "note": "morning"}],
    "dayNotes": {"2026-12-14": {"tag": "sleep", "text": "slept badly"}},
    "routines": [{"id": "r1", "name": "Full body", "ex": [{"id": "0003", "sets": 3}]}],
    "customEx": [{"id": "0003", "name": "Back Squat", "muscles": ["quads"]}],
}


@pytest.fixture(autouse=True)
def fresh_code_brake():
    sharing_routes._FAILS.clear()
    yield
    sharing_routes._FAILS.clear()


def make_admin(username: str) -> None:
    with Session(get_engine()) as db:
        user = db.scalar(select(User).where(User.username == username))
        assert user is not None
        user.is_admin = True
        db.commit()


def seed_profile(username: str) -> None:
    with Session(get_engine()) as db:
        user = db.scalar(select(User).where(User.username == username))
        assert user is not None
        db.merge(OpenGymState(user_id=user.id, rev=1, state=PROFILE))
        db.commit()


def connected(client, scopes: dict[str, str]) -> tuple[dict, dict, str]:
    """A member, a trainer, and an accepted connection with these scopes."""

    register(client, username="lakshan")
    member = {"Authorization": f"Bearer {web_login(client, username='lakshan')}"}
    make_admin("lakshan")
    register(client, username="marco")
    trainer = {"Authorization": f"Bearer {web_login(client, username='marco')}"}
    client.post("/api/admin/users/trainer", json={"username": "marco", "free": True}, headers=member)
    seed_profile("lakshan")

    code = client.post("/api/trainer/codes", json={}, headers=trainer).json()["code"]
    consent = client.get("/api/sharing", headers=member).json()["consent"]
    grant_id = client.post(
        "/api/sharing/connect",
        json={"code": code, "scopes": scopes, "consent": consent},
        headers=member,
    ).json()["id"]
    client.post("/api/trainer/requests/answer", json={"id": grant_id, "accept": True}, headers=trainer)
    return member, trainer, grant_id


def member_id(client, headers) -> str:
    return client.get("/api/sharing", headers=headers).json() and str(
        client.get("/api/v1/auth/me", headers=headers).json()["id"]
    )


def test_the_overview_says_how_the_member_is_training(client, monkeypatch):
    # The fixture's only workout is dated 2026-12-15, so the week that contains it is
    # "this week" only while today is inside 2026-12-14..2026-12-20. Pin today rather
    # than move the fixture: the assertion is about counting a week's sessions, and a
    # test that changes its answer with the calendar fails for everyone after a Sunday.
    from app.modules.sharing import dashboard as dashboard_module

    monkeypatch.setattr(dashboard_module, "_today", lambda: "2026-12-16")
    member, trainer, _ = connected(client, {"metrics": "view", "workouts": "view", "bodyweight": "view"})
    listed = client.get("/api/trainer/members", headers=trainer)
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert len(body["members"]) == 1
    row = body["members"][0]
    assert row["levels"]["workouts"] == "view"
    assert row["paused"] is None
    assert row["summary"]["lastWorkout"] == "2026-12-15"
    assert row["summary"]["week"]["done"] >= 1
    assert row["summary"]["weight"]["last"] == 78.5
    # Names for the record flag, from the member's own custom exercises.
    assert [one["name"] for one in row["exNames"]] == ["Back Squat"]


def test_the_detail_carries_only_the_categories_that_were_granted(client):
    member, trainer, _ = connected(client, {"metrics": "view", "workouts": "view"})
    who = client.get("/api/v1/auth/me", headers=member).json()["id"]
    answer = client.get(f"/api/trainer/member?id={who}", headers=trainer)
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert set(body["shared"]) == {"metrics", "workouts"}
    assert "workouts" in body and len(body["workouts"]["list"]) == 2
    # Nothing that was not granted is in the answer at all, not even empty.
    for absent in ("bodyweight", "measurements", "notes", "photos", "plans", "nutrition"):
        assert absent not in body, absent
    assert body["levels"]["photos"] == "off"


def test_asking_for_a_category_directly_does_not_get_it(client):
    member, trainer, _ = connected(client, {"workouts": "view"})
    who = client.get("/api/v1/auth/me", headers=member).json()["id"]
    answer = client.get(
        f"/api/trainer/member?id={who}&category=bodyweight&cat=photos&levels=apply", headers=trainer
    )
    assert answer.status_code == 200
    body = answer.json()
    assert "bodyweight" not in body and "photos" not in body
    assert body["levels"]["bodyweight"] == "off"


def test_a_look_is_written_once_a_day_per_category(client):
    member, trainer, _ = connected(client, {"metrics": "view", "workouts": "view"})
    who = client.get("/api/v1/auth/me", headers=member).json()["id"]
    client.get(f"/api/trainer/member?id={who}", headers=trainer)
    client.get(f"/api/trainer/member?id={who}", headers=trainer)

    log = client.get("/api/sharing/log?limit=50", headers=member).json()["log"]
    looks = [row for row in log if row["ev"] == "access"]
    assert sorted(row["cat"] for row in looks) == ["metrics", "workouts"]
    # Two reads, one line each: the count is in the line, not in more lines.
    assert all(row["n"] == 2 for row in looks)
    assert all(row["actor"]["name"] == "marco" for row in looks)


def test_a_paused_connection_reads_nothing(client):
    member, trainer, _ = connected(client, {"metrics": "view", "workouts": "view"})
    who = client.get("/api/v1/auth/me", headers=member).json()["id"]
    client.post("/api/admin/users/trainer", json={"username": "marco", "free": False}, headers=member)

    listed = client.get("/api/trainer/members", headers=trainer).json()
    assert listed["members"][0]["paused"] == "not-trainer"
    assert listed["members"][0]["summary"].get("lastWorkout") is None

    detail = client.get(f"/api/trainer/member?id={who}", headers=trainer)
    assert detail.status_code == 403
    assert detail.json()["code"] == "no-grant"


def test_an_ended_connection_reads_nothing(client):
    member, trainer, grant_id = connected(client, {"metrics": "view"})
    who = client.get("/api/v1/auth/me", headers=member).json()["id"]
    client.post("/api/sharing/disconnect", json={"id": grant_id}, headers=member)
    assert client.get(f"/api/trainer/member?id={who}", headers=trainer).status_code == 403
    assert client.get("/api/trainer/members", headers=trainer).json()["members"] == []


def test_a_stranger_reads_nothing(client):
    member, trainer, _ = connected(client, {"metrics": "view"})
    who = client.get("/api/v1/auth/me", headers=member).json()["id"]
    register(client, username="priya")
    other = {"Authorization": f"Bearer {web_login(client, username='priya')}"}
    assert client.get(f"/api/trainer/member?id={who}", headers=other).status_code == 403
    assert client.get("/api/trainer/members", headers=other).json()["members"] == []


def test_the_parts_of_the_write_side_that_are_not_built_are_missing(client):
    member, trainer, _ = connected(client, {"workouts": "apply"})
    who = client.get("/api/v1/auth/me", headers=member).json()["id"]
    # Changes, comments, assigning a routine and the inbox all exist now
    # (tests/test_trainer_write.py) and refuse what is not there. The screens are the rest.
    assert client.post("/api/trainer/ops", json={"memberId": who}, headers=trainer).json()["code"] == "bad-op"
    assert client.post("/api/trainer/comment", json={"memberId": who}, headers=trainer).json()["code"] == "empty"
    assert client.post("/api/trainer/assign", json={"memberIds": [who]}, headers=trainer).json()["code"] == "no-routine"


def test_the_member_cannot_read_the_trainer_s_side_of_their_own_grant(client):
    member, _, _ = connected(client, {"metrics": "view"})
    who = client.get("/api/v1/auth/me", headers=member).json()["id"]
    assert client.get(f"/api/trainer/member?id={who}", headers=member).status_code == 403

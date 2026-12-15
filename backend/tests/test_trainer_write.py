"""A trainer's change to a member's training, and the member's undo of it."""

from __future__ import annotations

import copy
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_engine
from app.modules.opengym_compat.routes import OpenGymState
from app.modules.sharing import routes as sharing_routes
from app.modules.users.models import User
from tests.conftest import register, web_login

ROUTINE = {"name": "Upper A", "ex": [{"id": "0001", "sets": 4}]}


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


def seed(username: str, state: dict) -> None:
    with Session(get_engine()) as db:
        user = db.scalar(select(User).where(User.username == username))
        assert user is not None
        db.merge(OpenGymState(user_id=user.id, rev=1, state=state))
        db.commit()


def state_of(username: str) -> dict:
    with Session(get_engine()) as db:
        user = db.scalar(select(User).where(User.username == username))
        assert user is not None
        row = db.get(OpenGymState, user.id)
        return dict(row.state or {})


def connected(client, scopes: dict[str, str]) -> tuple[dict, dict]:
    register(client, username="lakshan")
    member = {"Authorization": f"Bearer {web_login(client, username='lakshan')}"}
    make_admin("lakshan")
    register(client, username="marco")
    trainer = {"Authorization": f"Bearer {web_login(client, username='marco')}"}
    client.post("/api/admin/users/trainer", json={"username": "marco", "free": True}, headers=member)
    seed("lakshan", {"unit": "kg", "routines": [{"id": "r1", "name": "Full body", "ex": [{"id": "0003", "sets": 3}], "_ts": 1}], "week": {"1": ["r1"]}})
    code = client.post("/api/trainer/codes", json={}, headers=trainer).json()["code"]
    consent = client.get("/api/sharing", headers=member).json()["consent"]
    grant_id = client.post(
        "/api/sharing/connect",
        json={"code": code, "scopes": scopes, "consent": consent},
        headers=member,
    ).json()["id"]
    client.post("/api/trainer/requests/answer", json={"id": grant_id, "accept": True}, headers=trainer)
    return member, trainer


def whoami(client, headers) -> str:
    return str(client.get("/api/v1/auth/me", headers=headers).json()["id"])


def put_routine(client, member, trainer) -> dict:
    answer = client.post(
        "/api/trainer/ops",
        json={"memberId": whoami(client, member), "ops": [{"op": "routine.put", "routine": ROUTINE}]},
        headers=trainer,
    )
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_a_trainer_who_may_change_directly_puts_a_routine_in_the_member_s_plans(client):
    member, trainer = connected(client, {"plans": "apply"})
    body = put_routine(client, member, trainer)
    assert body["applied"] == 1
    assert body["categories"] == ["plans"]
    state = state_of("lakshan")
    added = [r for r in state["routines"] if str(r["id"]).startswith("tr_")]
    assert len(added) == 1
    assert added[0]["name"] == "Upper A"
    assert added[0]["_by"]["name"] == "marco"
    # The member's own routine is untouched.
    assert any(r["id"] == "r1" for r in state["routines"])


def test_a_trainer_who_may_only_suggest_changes_nothing(client):
    member, trainer = connected(client, {"plans": "suggest"})
    answer = client.post(
        "/api/trainer/ops",
        json={"memberId": whoami(client, member), "ops": [{"op": "routine.put", "routine": ROUTINE}]},
        headers=trainer,
    )
    assert answer.status_code == 403
    assert answer.json()["code"] == "level"
    assert [r["id"] for r in state_of("lakshan")["routines"]] == ["r1"]


def test_a_view_only_category_is_never_written(client):
    member, trainer = connected(client, {"workouts": "view"})
    answer = client.post(
        "/api/trainer/ops",
        json={
            "memberId": whoami(client, member),
            "ops": [{"op": "workout.add", "workout": {"d": "2026-12-16", "name": "Legs", "entries": [{"id": "0003", "sets": [{"w": 100, "r": 5}]}]}}],
        },
        headers=trainer,
    )
    assert answer.status_code == 403
    assert "workouts" not in state_of("lakshan")


def test_a_paused_grant_writes_nothing(client):
    member, trainer = connected(client, {"plans": "apply"})
    client.post("/api/admin/users/trainer", json={"username": "marco", "free": False}, headers=member)
    answer = client.post(
        "/api/trainer/ops",
        json={"memberId": whoami(client, member), "ops": [{"op": "routine.put", "routine": ROUTINE}]},
        headers=trainer,
    )
    assert answer.status_code == 403
    assert len(state_of("lakshan")["routines"]) == 1


def test_a_stranger_cannot_write_into_someone_s_plans(client):
    member, _ = connected(client, {"plans": "apply"})
    register(client, username="sam")
    sam = {"Authorization": f"Bearer {web_login(client, username='sam')}"}
    answer = client.post(
        "/api/trainer/ops",
        json={"memberId": whoami(client, member), "ops": [{"op": "routine.put", "routine": ROUTINE}]},
        headers=sam,
    )
    assert answer.status_code == 403
    assert answer.json()["code"] == "no-grant"


def test_a_malformed_op_is_refused_before_anything_is_written(client):
    member, trainer = connected(client, {"plans": "apply"})
    answer = client.post(
        "/api/trainer/ops",
        json={"memberId": whoami(client, member), "ops": [{"op": "profile.wipe"}]},
        headers=trainer,
    )
    assert answer.status_code == 400
    assert answer.json()["code"] == "bad-op"
    assert len(state_of("lakshan")["routines"]) == 1


def test_the_member_sees_the_change_and_can_undo_it(client):
    member, trainer = connected(client, {"plans": "apply"})
    change = put_routine(client, member, trainer)
    listed = client.get("/api/sharing/changes", headers=member).json()["changes"]
    assert len(listed) == 1
    assert listed[0]["id"] == change["changeId"]
    assert listed[0]["by"]["name"] == "marco"
    assert listed[0]["canUndo"] is True

    undo = client.post("/api/sharing/undo", json={"id": change["changeId"]}, headers=member)
    assert undo.status_code == 200, undo.text
    assert [r["id"] for r in state_of("lakshan")["routines"]] == ["r1"]
    # Undone once, and the member's log says so.
    assert client.post("/api/sharing/undo", json={"id": change["changeId"]}, headers=member).status_code == 409
    log = client.get("/api/sharing/log", headers=member).json()["log"]
    assert any(row.get("ev") == "trainer.undo" for row in log)
    assert client.get("/api/sharing/changes", headers=member).json()["changes"][0]["canUndo"] is False


def test_the_member_s_own_edit_since_asks_before_undoing(client):
    member, trainer = connected(client, {"plans": "apply"})
    change = put_routine(client, member, trainer)
    # The member edits the routine the trainer made, on their own device.
    with Session(get_engine()) as db:
        user = db.scalar(select(User).where(User.username == "lakshan"))
        row = db.get(OpenGymState, user.id)
        state = copy.deepcopy(row.state or {})
        for routine in state["routines"]:
            if str(routine["id"]).startswith("tr_"):
                routine["name"] = "Upper A, mine now"
        row.state = state
        db.add(row)
        db.commit()

    asked = client.post("/api/sharing/undo", json={"id": change["changeId"]}, headers=member)
    assert asked.status_code == 409
    assert asked.json()["code"] == "changed-since"
    # The change is still there, and still undoable when they insist.
    assert any(str(r["id"]).startswith("tr_") for r in state_of("lakshan")["routines"])
    forced = client.post("/api/sharing/undo", json={"id": change["changeId"], "force": True}, headers=member)
    assert forced.status_code == 200
    assert [r["id"] for r in state_of("lakshan")["routines"]] == ["r1"]


def test_another_member_cannot_undo_it(client):
    member, trainer = connected(client, {"plans": "apply"})
    change = put_routine(client, member, trainer)
    register(client, username="dana")
    dana = {"Authorization": f"Bearer {web_login(client, username='dana')}"}
    assert client.post("/api/sharing/undo", json={"id": change["changeId"]}, headers=dana).status_code == 404

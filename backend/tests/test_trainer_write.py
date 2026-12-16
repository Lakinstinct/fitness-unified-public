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


def test_a_trainer_who_may_only_suggest_writes_nothing(client):
    member, trainer = connected(client, {"plans": "suggest"})
    answer = client.post(
        "/api/trainer/ops",
        json={"memberId": whoami(client, member), "ops": [{"op": "routine.put", "routine": ROUTINE}]},
        headers=trainer,
    )
    # It becomes a suggestion in the member's inbox, and the member's own plans are untouched.
    assert answer.status_code == 200
    assert answer.json()["applied"] == 0
    assert answer.json()["suggested"] == 1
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


# ---------------------------------------------------------------- suggestions, comments, the inbox


def suggest_routine(client, member, trainer, message=None):
    body = {"memberId": whoami(client, member), "ops": [{"op": "routine.put", "routine": ROUTINE}]}
    if message:
        body["message"] = message
    return client.post("/api/trainer/ops", json=body, headers=trainer)


def test_a_suggest_level_trainer_proposes_and_the_member_decides(client):
    member, trainer = connected(client, {"plans": "suggest"})
    answer = suggest_routine(client, member, trainer, "Give this a go")
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["applied"] == 0
    assert body["suggested"] == 1
    assert body["suggestionId"]
    # Nothing was written into the member's plans.
    assert [r["id"] for r in state_of("lakshan")["routines"]] == ["r1"]

    inbox = client.get("/api/sharing/inbox", headers=member).json()
    assert inbox["unseen"] == 1
    item = inbox["items"][0]
    assert item["kind"] == "suggest"
    assert item["from"]["name"] == "marco"
    assert item["message"] == "Give this a go"
    # What it would do, in words; the operations stay on the server.
    assert item["summary"][0]["name"] == "Upper A"
    assert "ops" not in item

    taken = client.post("/api/sharing/inbox/answer", json={"id": item["id"], "accept": True}, headers=member)
    assert taken.status_code == 200, taken.text
    assert taken.json()["status"] == "accepted"
    state = state_of("lakshan")
    assert len([r for r in state["routines"] if str(r["id"]).startswith("tr_")]) == 1
    # Accepted changes are the member's own, and undoable like any other.
    listed = client.get("/api/sharing/changes", headers=member).json()["changes"]
    assert listed[0]["accepted"] is True
    assert listed[0]["canUndo"] is True


def test_a_suggestion_can_be_left_alone(client):
    member, trainer = connected(client, {"plans": "suggest"})
    suggest_routine(client, member, trainer)
    item = client.get("/api/sharing/inbox", headers=member).json()["items"][0]
    left = client.post("/api/sharing/inbox/answer", json={"id": item["id"], "accept": False}, headers=member)
    assert left.json()["status"] == "declined"
    assert [r["id"] for r in state_of("lakshan")["routines"]] == ["r1"]
    # And it cannot be answered twice.
    again = client.post("/api/sharing/inbox/answer", json={"id": item["id"], "accept": True}, headers=member)
    assert again.status_code == 410


def test_a_suggestion_lapses_when_the_connection_ends(client):
    member, trainer = connected(client, {"plans": "suggest"})
    suggest_routine(client, member, trainer)
    item = client.get("/api/sharing/inbox", headers=member).json()["items"][0]
    client.post("/api/sharing/disconnect", json={"id": client.get("/api/sharing", headers=member).json()["connections"][0]["id"]}, headers=member)
    answer = client.post("/api/sharing/inbox/answer", json={"id": item["id"], "accept": True}, headers=member)
    assert answer.status_code == 410
    assert answer.json()["code"] == "expired"
    assert [r["id"] for r in state_of("lakshan")["routines"]] == ["r1"]


def test_a_comment_lands_in_the_inbox_and_reads_as_read(client):
    member, trainer = connected(client, {"workouts": "view"})
    workout_id = "2026-12-15|1000"
    seed("lakshan", {**state_of("lakshan"), "workouts": [
        {"d": "2026-12-15", "start": 1000, "end": 2000, "name": "Squat day", "entries": [{"id": "0003", "sets": [{"w": 100, "r": 5}]}]}
    ]})
    said = client.post(
        "/api/trainer/comment",
        json={"memberId": whoami(client, member), "workoutId": workout_id, "text": "Nice depth on the last set."},
        headers=trainer,
    )
    assert said.status_code == 200, said.text
    item = client.get("/api/sharing/inbox", headers=member).json()["items"][0]
    assert item["kind"] == "comment"
    assert item["text"] == "Nice depth on the last set."
    assert item["workout"]["name"] == "Squat day"
    read = client.post("/api/sharing/inbox/answer", json={"id": item["id"]}, headers=member)
    assert read.json()["status"] == "read"


def test_a_comment_needs_the_workouts_category(client):
    member, trainer = connected(client, {"metrics": "view"})
    who = whoami(client, member)
    answer = client.post("/api/trainer/comment", json={"memberId": who, "workoutId": "x", "text": "hi"}, headers=trainer)
    assert answer.status_code == 403
    assert answer.json()["code"] == "level"


def test_a_comment_needs_a_workout_they_actually_have(client):
    member, trainer = connected(client, {"workouts": "view"})
    who = whoami(client, member)
    # Viewing workouts is enough to comment on one (upstream's permissions.js), but only on a
    # workout that is really there.
    answer = client.post("/api/trainer/comment", json={"memberId": who, "workoutId": "x", "text": "hi"}, headers=trainer)
    assert answer.status_code == 404
    assert answer.json()["code"] == "no-workout"


def test_marking_the_inbox_seen(client):
    member, trainer = connected(client, {"plans": "suggest"})
    suggest_routine(client, member, trainer)
    assert client.get("/api/sharing/inbox", headers=member).json()["unseen"] == 1
    assert client.post("/api/sharing/inbox/seen", json={}, headers=member).json()["seen"] == 1
    assert client.get("/api/sharing/inbox", headers=member).json()["unseen"] == 0


# ---------------------------------------------------------------- assigning a routine


def trainer_routine(client, trainer) -> str:
    """A routine in the trainer's own document, with a custom exercise it needs."""
    with Session(get_engine()) as db:
        user = db.scalar(select(User).where(User.username == "marco"))
        row = db.get(OpenGymState, user.id)
        row = row or OpenGymState(user_id=user.id, rev=0, state={})
        row.state = {
            **(row.state or {}),
            "routines": [{"id": "tr-own", "name": "Base block", "ex": [{"id": "cx1", "sets": 3}], "_ts": 3}],
            "customEx": [{"id": "cx1", "name": "Sled push", "muscles": ["quads"], "photo": {"hash": "a" * 64}}],
        }
        db.merge(row)
        db.commit()
    return "tr-own"


def test_assigning_a_routine_copies_it_into_a_member_who_allows_changes(client):
    member, trainer = connected(client, {"plans": "apply"})
    routine_id = trainer_routine(client, trainer)
    answer = client.post(
        "/api/trainer/assign",
        json={"routineId": routine_id, "memberIds": [whoami(client, member)], "day": 2, "message": "Start with this."},
        headers=trainer,
    )
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert (body["applied"], body["suggested"], body["skipped"]) == (1, 0, 0)
    state = state_of("lakshan")
    copy = next(r for r in state["routines"] if str(r.get("id", "")).startswith("tr_"))
    assert copy["name"] == "Base block"
    # The copy says where it came from, and the trainer's custom exercise came with it.
    assert copy["origin"]["kind"] == "trainer"
    assert copy["origin"]["sourceId"] == "tr-own"
    assert copy["origin"]["by"] == "marco"
    assert any(one.get("id") == "cx1" for one in state["customEx"])
    # Media never travels: the exercise's picture stayed with the trainer.
    assert "photo" not in next(one for one in state["customEx"] if one.get("id") == "cx1")
    # And it is on the weekday that was asked for.
    assert state["week"]["2"] == [copy["id"]]
    # The member's message came with it, and it can be undone like any other change.
    inbox = client.get("/api/sharing/inbox", headers=member).json()["items"]
    assert inbox[0]["kind"] == "comment" and inbox[0]["text"] == "Start with this."
    assert client.get("/api/sharing/changes", headers=member).json()["changes"][0]["canUndo"] is True


def test_assigning_proposes_where_the_member_only_allows_suggestions(client):
    member, trainer = connected(client, {"plans": "suggest"})
    routine_id = trainer_routine(client, trainer)
    answer = client.post(
        "/api/trainer/assign",
        json={"routineId": routine_id, "memberIds": [whoami(client, member)]},
        headers=trainer,
    )
    assert answer.json()["suggested"] == 1
    assert [r["id"] for r in state_of("lakshan")["routines"]] == ["r1"]
    assert client.get("/api/sharing/inbox", headers=member).json()["items"][0]["kind"] == "suggest"


def test_assigning_skips_a_member_who_did_not_share_their_plans(client):
    member, trainer = connected(client, {"metrics": "view"})
    routine_id = trainer_routine(client, trainer)
    answer = client.post(
        "/api/trainer/assign",
        json={"routineId": routine_id, "memberIds": [whoami(client, member)]},
        headers=trainer,
    )
    body = answer.json()
    assert body["skipped"] == 1
    assert body["results"][0]["reason"] == "level"
    # They share something, so the trainer may know who they are; their plans are untouched.
    assert body["results"][0]["name"] == "lakshan"
    assert len(state_of("lakshan")["routines"]) == 1


def test_assigning_never_names_a_stranger(client):
    member, trainer = connected(client, {"plans": "apply"})
    routine_id = trainer_routine(client, trainer)
    register(client, username="dana")
    dana = {"Authorization": f"Bearer {web_login(client, username='dana')}"}
    body = client.post(
        "/api/trainer/assign",
        json={"routineId": routine_id, "memberIds": [whoami(client, dana)]},
        headers=trainer,
    ).json()
    # Nothing is shared with this trainer, so the id list does not turn into a phone book.
    assert body["results"][0]["reason"] == "not-shared"
    assert body["results"][0]["name"] == ""


def test_assigning_needs_one_of_your_own_routines(client):
    member, trainer = connected(client, {"plans": "apply"})
    missing = client.post(
        "/api/trainer/assign",
        json={"routineId": "not-mine", "memberIds": [whoami(client, member)]},
        headers=trainer,
    )
    assert missing.status_code == 404
    too_many = client.post(
        "/api/trainer/assign",
        json={"routineId": "tr-own", "memberIds": [whoami(client, member)] * 51},
        headers=trainer,
    )
    assert too_many.status_code == 400


# ---------------------------------------------------------------- what one connection sees

def test_the_member_can_see_exactly_what_the_trainer_sees(client):
    member, trainer = connected(client, {"metrics": "view", "workouts": "apply"})
    grant_id = client.get("/api/sharing", headers=member).json()["connections"][0]["id"]
    seen = client.get(f"/api/sharing/preview?grant={grant_id}", headers=member)
    assert seen.status_code == 200, seen.text
    body = seen.json()
    # Only what was shared, and nothing beyond a look: the trainer may change workouts, but the
    # preview is what they see, so every shared category reads as view.
    assert set(body["shared"]) == {"metrics", "workouts"}
    assert body["levels"]["workouts"] == "apply"
    for category in body["shared"]:
        assert body["levels"][category] != "off"
    assert "bodyweight" not in body


def test_a_preview_of_someone_else_s_connection_is_not_found(client):
    member, trainer = connected(client, {"metrics": "view"})
    grant_id = client.get("/api/sharing", headers=member).json()["connections"][0]["id"]
    register(client, username="dana")
    dana = {"Authorization": f"Bearer {web_login(client, username='dana')}"}
    assert client.get(f"/api/sharing/preview?grant={grant_id}", headers=dana).status_code == 404

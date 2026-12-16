"""Connecting a member to a trainer: codes, consent, the grant, and the log."""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_engine
from app.modules.sharing import routes as sharing_routes
from app.modules.users.models import User
from tests.conftest import register, web_login


@pytest.fixture(autouse=True)
def fresh_code_brake():
    """The wrong-code brake lives in memory on purpose, so it outlives a request."""

    sharing_routes._FAILS.clear()
    yield
    sharing_routes._FAILS.clear()


def make_admin(username: str) -> None:
    """The account that appoints trainers, as openGym's admin is."""

    with Session(get_engine()) as db:
        user = db.scalar(select(User).where(User.username == username))
        assert user is not None
        user.is_admin = True
        db.commit()


def signed_in(client, username: str) -> dict:
    register(client, username=username)
    token = web_login(client, username=username)
    return {"Authorization": f"Bearer {token}"}


def consent_of(client, headers) -> dict:
    return client.get("/api/sharing", headers=headers).json()["consent"]


def a_code(client, trainer_headers) -> str:
    response = client.post("/api/trainer/codes", json={}, headers=trainer_headers)
    assert response.status_code == 200, response.text
    return response.json()["code"]


def appoint(client, owner_headers, username: str, free: bool = True) -> None:
    response = client.post(
        "/api/admin/users/trainer", json={"username": username, "free": free}, headers=owner_headers
    )
    assert response.status_code == 200, response.text


def setup(client):
    """An owner (the member), and a trainer they appoint."""

    owner = signed_in(client, "lakshan")
    make_admin("lakshan")
    trainer = signed_in(client, "marco")
    appoint(client, owner, "marco")
    return owner, trainer


def test_a_member_connects_to_a_trainer_with_a_code(client):
    member, trainer = setup(client)
    code = a_code(client, trainer)

    seen = client.post("/api/sharing/code", json={"code": code}, headers=member)
    assert seen.status_code == 200, seen.text
    card = seen.json()
    assert card["kind"] == "trainer"
    assert card["trainer"]["name"] == "marco"
    assert card["defaults"]["workouts"] == "view"
    assert card["consent"]["v"] == 1

    consent = card["consent"]
    joined = client.post(
        "/api/sharing/connect",
        json={
            "code": code,
            "scopes": {"workouts": "apply", "bodyweight": "view"},
            "consent": {"v": consent["v"], "hash": consent["hash"]},
            "lang": "en",
        },
        headers=member,
    )
    assert joined.status_code == 200, joined.text
    body = joined.json()
    assert body["status"] == "pending"

    # Nothing is shared until the trainer says yes.
    mine = client.get("/api/sharing", headers=member).json()
    assert mine["connections"][0]["status"] == "pending"
    assert mine["connections"][0]["scopes"]["workouts"] == "apply"

    waiting = client.get("/api/trainer", headers=trainer).json()
    assert [r["member"]["name"] for r in waiting["requests"]] == ["lakshan"]
    assert waiting["members"] == []

    answered = client.post(
        "/api/trainer/requests/answer", json={"id": waiting["requests"][0]["id"], "accept": True}, headers=trainer
    )
    assert answered.status_code == 200, answered.text
    assert answered.json()["status"] == "active"

    mine = client.get("/api/sharing", headers=member).json()
    assert mine["connections"][0]["status"] == "active"
    assert mine["connections"][0]["paused"] is None
    theirs = client.get("/api/trainer", headers=trainer).json()
    assert theirs["members"][0]["levels"]["workouts"] == "apply"
    assert theirs["members"][0]["levels"]["photos"] == "off"


def test_a_code_is_single_use(client):
    member, trainer = setup(client)
    other = signed_in(client, "priya")
    code = a_code(client, trainer)
    consent = consent_of(client, member)
    payload = {
        "code": code,
        "scopes": {"workouts": "view"},
        "consent": {"v": consent["v"], "hash": consent["hash"]},
    }
    assert client.post("/api/sharing/connect", json=payload, headers=member).status_code == 200
    again = client.post("/api/sharing/connect", json=payload, headers=other)
    assert again.status_code == 404
    assert again.json()["code"] == "code-invalid"


def test_a_used_up_code_cannot_even_be_looked_at(client):
    member, trainer = setup(client)
    other = signed_in(client, "priya")
    code = a_code(client, trainer)
    consent = consent_of(client, member)
    client.post(
        "/api/sharing/connect",
        json={"code": code, "scopes": {"workouts": "view"}, "consent": consent},
        headers=member,
    )
    assert client.post("/api/sharing/code", json={"code": code}, headers=other).status_code == 404


def test_a_code_is_read_the_way_it_was_printed(client):
    member, trainer = setup(client)
    code = a_code(client, trainer)
    # Lower case, spaces instead of dashes, no prefix: still the same code.
    # Only the prefix goes: replace("TR", "") also ate a TR inside the code's own body, which
    # made this test fail whenever the generator drew one (CI, 2026-12-16).
    typed = code.removeprefix("TR-").replace("-", " ").strip().lower()
    assert client.post("/api/sharing/code", json={"code": typed}, headers=member).status_code == 200


def test_the_consent_has_to_be_the_current_text(client):
    member, trainer = setup(client)
    code = a_code(client, trainer)
    stale = client.post(
        "/api/sharing/connect",
        json={"code": code, "scopes": {"workouts": "view"}, "consent": {"v": 0, "hash": "0" * 64}},
        headers=member,
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "consent-outdated"
    assert stale.json()["consent"]["v"] == 1


def test_sharing_nothing_is_refused(client):
    member, trainer = setup(client)
    code = a_code(client, trainer)
    consent = consent_of(client, member)
    response = client.post(
        "/api/sharing/connect",
        json={"code": code, "scopes": {"workouts": "off"}, "consent": consent},
        headers=member,
    )
    assert response.status_code == 400
    assert response.json()["code"] == "nothing-shared"


def test_a_trainer_cannot_use_their_own_code(client):
    _, trainer = setup(client)
    code = a_code(client, trainer)
    response = client.post("/api/sharing/code", json={"code": code}, headers=trainer)
    assert response.status_code == 400
    assert response.json()["code"] == "self"


def test_only_a_trainer_can_make_a_code(client):
    member, _ = setup(client)
    response = client.post("/api/trainer/codes", json={}, headers=member)
    assert response.status_code == 403
    assert response.json()["code"] == "not-trainer"


def test_changing_scopes_writes_a_new_consent_and_keeps_the_old_one(client):
    member, trainer = setup(client)
    code = a_code(client, trainer)
    consent = consent_of(client, member)
    grant_id = client.post(
        "/api/sharing/connect",
        json={"code": code, "scopes": {"workouts": "view"}, "consent": consent},
        headers=member,
    ).json()["id"]
    client.post("/api/trainer/requests/answer", json={"id": grant_id, "accept": True}, headers=trainer)

    changed = client.post(
        "/api/sharing/update",
        json={"id": grant_id, "scopes": {"workouts": "suggest", "bodyweight": "apply"}, "consent": consent},
        headers=member,
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["scopes"]["workouts"] == "suggest"

    export = client.get("/api/sharing/export", headers=member).json()
    consents = export["consents"]
    assert len(consents) == 2
    # The first one is revoked, not deleted: what was agreed to on the day stays provable.
    assert consents[0]["revokedAt"] is not None
    assert consents[1]["revokedAt"] is None
    assert consents[1]["scopes"]["bodyweight"] == "apply"
    events = [row["ev"] for row in export["log"]]
    assert "grant.create" in events and "grant.update" in events


def test_the_member_ends_it_and_the_trainer_loses_the_member(client):
    member, trainer = setup(client)
    code = a_code(client, trainer)
    consent = consent_of(client, member)
    grant_id = client.post(
        "/api/sharing/connect",
        json={"code": code, "scopes": {"workouts": "view"}, "consent": consent},
        headers=member,
    ).json()["id"]
    client.post("/api/trainer/requests/answer", json={"id": grant_id, "accept": True}, headers=trainer)
    assert client.get("/api/trainer", headers=trainer).json()["members"]

    assert client.post("/api/sharing/disconnect", json={"id": grant_id}, headers=member).status_code == 200
    assert client.get("/api/sharing", headers=member).json()["connections"] == []
    assert client.get("/api/trainer", headers=trainer).json()["members"] == []
    # Ending it is in the member's log, and it says who ended it.
    log = client.get("/api/sharing/log", headers=member).json()["log"]
    ended = [row for row in log if row["ev"] == "grant.end"]
    assert ended and ended[0]["actor"]["kind"] == "self"


def test_a_trainer_who_is_no_longer_a_trainer_pauses_the_connection(client):
    member, trainer = setup(client)
    code = a_code(client, trainer)
    consent = consent_of(client, member)
    grant_id = client.post(
        "/api/sharing/connect",
        json={"code": code, "scopes": {"workouts": "view"}, "consent": consent},
        headers=member,
    ).json()["id"]
    client.post("/api/trainer/requests/answer", json={"id": grant_id, "accept": True}, headers=trainer)

    appoint(client, member, "marco", free=False)
    mine = client.get("/api/sharing", headers=member).json()
    assert mine["connections"][0]["status"] == "active"
    assert mine["connections"][0]["paused"] == "not-trainer"


def test_the_log_pages_newest_first(client):
    member, trainer = setup(client)
    for _ in range(3):
        code = a_code(client, trainer)
        client.post("/api/sharing/decline", json={"code": code}, headers=member)
    page = client.get("/api/sharing/log?limit=2", headers=member).json()
    assert len(page["log"]) == 2
    assert page["nextBefore"] is not None
    rest = client.get(f"/api/sharing/log?limit=2&before={page['nextBefore']}", headers=member).json()
    assert len(rest["log"]) == 1
    assert all(row["ev"] == "invite.decline" for row in page["log"] + rest["log"])


def test_a_wrong_code_is_counted_and_then_paused(client):
    member, _ = setup(client)
    # Eight wrong tries are answered as wrong; the ninth is told to wait.
    codes = [
        client.post("/api/sharing/code", json={"code": "TR-AAAAA-BBBBB"}, headers=member).json()["code"]
        for _ in range(8)
    ]
    assert codes == ["code-invalid"] * 8
    paused = client.post("/api/sharing/code", json={"code": "TR-AAAAA-BBBBB"}, headers=member)
    assert paused.status_code == 429
    assert paused.json()["code"] == "code-paused"


def test_a_code_can_be_revoked(client):
    member, trainer = setup(client)
    made = client.post("/api/trainer/codes", json={}, headers=trainer).json()
    assert client.post("/api/trainer/codes/revoke", json={"id": made["id"]}, headers=trainer).status_code == 200
    assert client.post("/api/sharing/code", json={"code": made["code"]}, headers=member).status_code == 404


def test_sharing_is_closed_to_a_stranger(client):
    assert client.get("/api/sharing").status_code == 401
    assert client.post("/api/sharing/code", json={"code": "TR-AAAAA-BBBBB"}).status_code == 401

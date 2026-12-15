"""One progress photo, read by a trainer: the grant is checked again for that file."""

from __future__ import annotations

import hashlib
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_engine
from app.modules.opengym_compat.media import _folder
from app.modules.opengym_compat.routes import OpenGymState
from app.modules.sharing import routes as sharing_routes
from app.modules.users.models import User
from tests.conftest import register, web_login

# The smallest real JPEG the media store accepts: it sniffs the bytes, so the file has to
# start like one. The rest of it is padding that makes two of them differ.
JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + b"photo" * 8
OTHER = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + b"other" * 8
DIGEST = hashlib.sha256(JPEG).hexdigest()
OTHER_DIGEST = hashlib.sha256(OTHER).hexdigest()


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


def connected(client, scopes: dict[str, str]) -> tuple[dict, dict, str]:
    register(client, username="lakshan")
    member = {"Authorization": f"Bearer {web_login(client, username='lakshan')}"}
    make_admin("lakshan")
    register(client, username="marco")
    trainer = {"Authorization": f"Bearer {web_login(client, username='marco')}"}
    client.post("/api/admin/users/trainer", json={"username": "marco", "free": True}, headers=member)

    state = {
        "unit": "kg",
        "dayPhotos": {
            DIGEST: {"d": "2026-12-14", "m": {"hash": DIGEST, "mime": "image/jpeg", "width": 800, "height": 600}},
        },
    }
    seed("lakshan", state)
    # The bytes, where the media store keeps a profile's files (the upload path itself is
    # tests/test_media.py's subject; here the subject is who may read them).
    put_bytes(whoami(client, member), DIGEST, JPEG, "jpg")

    code = client.post("/api/trainer/codes", json={}, headers=trainer).json()["code"]
    consent = client.get("/api/sharing", headers=member).json()["consent"]
    grant_id = client.post(
        "/api/sharing/connect",
        json={"code": code, "scopes": scopes, "consent": consent},
        headers=member,
    ).json()["id"]
    client.post("/api/trainer/requests/answer", json={"id": grant_id, "accept": True}, headers=trainer)
    return member, trainer, grant_id


def whoami(client, headers) -> str:
    return str(client.get("/api/v1/auth/me", headers=headers).json()["id"])


def put_bytes(user_id: str, digest: str, data: bytes, extension: str) -> None:
    (_folder(uuid.UUID(user_id)) / f"{digest}.{extension}").write_bytes(data)


def test_a_shared_photo_comes_back_as_bytes(client):
    member, trainer, _ = connected(client, {"photos": "view", "workouts": "view"})
    answer = client.get(f"/api/trainer/member/photo?id={whoami(client, member)}&hash={DIGEST}", headers=trainer)
    assert answer.status_code == 200, answer.text
    assert answer.content == JPEG
    assert answer.headers["content-type"] == "image/jpeg"
    assert answer.headers["etag"] == f'"{DIGEST}"'
    # It is not a public file: a cache may keep it, a shared one must not.
    assert "private" in answer.headers["cache-control"]


def test_the_member_can_see_that_their_trainer_looked(client):
    member, trainer, _ = connected(client, {"photos": "view"})
    client.get(f"/api/trainer/member/photo?id={whoami(client, member)}&hash={DIGEST}", headers=trainer)
    log = client.get("/api/sharing/log", headers=member).json()["log"]
    looks = [row for row in log if row.get("ev") == "access" and row.get("cat") == "photos"]
    assert looks, log
    assert looks[0]["actor"]["name"] == "marco"


def test_photos_that_were_not_shared_are_refused_even_with_the_hash(client):
    member, trainer, _ = connected(client, {"workouts": "view"})
    answer = client.get(f"/api/trainer/member/photo?id={whoami(client, member)}&hash={DIGEST}", headers=trainer)
    assert answer.status_code == 403
    assert answer.json()["code"] == "not-shared"


def test_a_paused_grant_reads_no_photo(client):
    member, trainer, _ = connected(client, {"photos": "view"})
    # Un-appointing the trainer pauses every grant of theirs (sharing/routes._paused).
    client.post("/api/admin/users/trainer", json={"username": "marco", "free": False}, headers=member)
    answer = client.get(f"/api/trainer/member/photo?id={whoami(client, member)}&hash={DIGEST}", headers=trainer)
    assert answer.status_code == 403


def test_a_file_that_is_not_one_of_that_member_s_photos_is_not_found(client):
    member, trainer, _ = connected(client, {"photos": "view"})
    who = whoami(client, member)
    # A well-formed hash that the member's document never mentions.
    assert client.get(f"/api/trainer/member/photo?id={who}&hash={OTHER_DIGEST}", headers=trainer).status_code == 404
    # Not a hash at all.
    assert client.get(f"/api/trainer/member/photo?id={who}&hash=nope", headers=trainer).status_code == 404


def test_another_member_s_photo_cannot_be_reached_through_this_one(client):
    member, trainer, _ = connected(client, {"photos": "view"})
    who = whoami(client, member)
    # A second member, with their own photo, sharing nothing with this trainer.
    register(client, username="dana")
    dana = {"Authorization": f"Bearer {web_login(client, username='dana')}"}
    put_bytes(whoami(client, dana), OTHER_DIGEST, OTHER, "jpg")
    # The trainer cannot name the other member at all, and this member's page will not
    # serve the other member's hash.
    assert client.get(f"/api/trainer/member/photo?id={whoami(client, dana)}&hash={OTHER_DIGEST}", headers=trainer).status_code == 403
    assert client.get(f"/api/trainer/member/photo?id={who}&hash={OTHER_DIGEST}", headers=trainer).status_code == 404


def test_a_stranger_gets_nothing(client):
    member, _, _ = connected(client, {"photos": "view"})
    register(client, username="sam")
    sam = {"Authorization": f"Bearer {web_login(client, username='sam')}"}
    answer = client.get(f"/api/trainer/member/photo?id={whoami(client, member)}&hash={DIGEST}", headers=sam)
    assert answer.status_code == 403
    assert client.get(f"/api/trainer/member/photo?id={whoami(client, member)}&hash={DIGEST}").status_code == 401

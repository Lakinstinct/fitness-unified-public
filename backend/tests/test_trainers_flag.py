"""The trainers flag: /api/config tells the app whether to show any of it, and to whom.

The screens (Settings → Trainer & gym, /trainer) appear on this key alone, so the key is the
whole gate. It must be absent for a stranger, present with no roles for a member who has not
connected a trainer, and name the trainer role for the trainer once a member says yes.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_engine
from app.modules.users.models import User
from tests.conftest import register, web_login


def sign_in(client, username: str) -> None:
    """Sign in the way openGym's own screen does, which is the cookie /api/config reads."""

    answer = client.post("/api/login/password", json={"name": username, "password": "correct-horse-9"})
    assert answer.status_code == 200, answer.text


def make_admin(username: str) -> None:
    with Session(get_engine()) as db:
        user = db.scalar(select(User).where(User.username == username))
        assert user is not None
        user.is_admin = True
        db.commit()


def connect_member(client) -> tuple[dict, dict]:
    """A member and their trainer, connected and accepted, in the shapes the app uses."""

    register(client, username="lakshan")
    member = {"Authorization": f"Bearer {web_login(client, username='lakshan')}"}
    make_admin("lakshan")
    register(client, username="marco")
    trainer = {"Authorization": f"Bearer {web_login(client, username='marco')}"}
    client.post("/api/admin/users/trainer", json={"username": "marco", "free": True}, headers=member)
    code = client.post("/api/trainer/codes", json={}, headers=trainer).json()["code"]
    consent = client.get("/api/sharing", headers=member).json()["consent"]
    grant_id = client.post(
        "/api/sharing/connect",
        json={"code": code, "scopes": {"metrics": "view"}, "consent": consent},
        headers=member,
    ).json()["id"]
    client.post("/api/trainer/requests/answer", json={"id": grant_id, "accept": True}, headers=trainer)
    return member, trainer


def test_a_stranger_is_told_nothing_about_trainers(client):
    body = client.get("/api/config").json()
    assert "trainers" not in body


def test_a_member_who_has_connected_nobody_sees_no_dashboard(client):
    register(client, username="lakshan")
    headers = {"Authorization": f"Bearer {web_login(client, username='lakshan')}"}
    sign_in(client, "lakshan")
    body = client.get("/api/config").json()
    assert body["trainers"]["on"] is True
    assert body["trainers"]["roles"] == {"trainer": False, "lead": False}
    # The member's own side is open to them: the code field, not the dashboard.
    assert client.get("/api/sharing", headers=headers).status_code == 200


def test_the_trainer_gets_the_dashboard_once_a_member_says_yes(client):
    connect_member(client)
    sign_in(client, "marco")
    assert client.get("/api/config").json()["trainers"]["roles"]["trainer"] is True
    # The member is not a trainer: the dashboard is the other person's screen, not theirs.
    sign_in(client, "lakshan")
    assert client.get("/api/config").json()["trainers"]["roles"]["trainer"] is False


def test_the_switch_turns_the_whole_feature_off(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "trainers", False)
    register(client, username="lakshan")
    web_login(client, username="lakshan")
    sign_in(client, "lakshan")
    assert "trainers" not in client.get("/api/config").json()

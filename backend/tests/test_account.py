"""The account, token and admin routes openGym's Settings and dashboard call.

These run against the same real database as the rest of the suite and drive the
routes the way openGym's client does: a cookie session, JSON bodies, and the
response shapes its components read.
"""

from __future__ import annotations

import pytest


def as_user(client, name: str = "lakshan", password: str = "correct-horse-9") -> None:
    """Sign in as an existing account, replacing whatever session the client holds."""

    client.post("/api/logout")
    response = client.post("/api/login/password", json={"name": name, "password": password})
    assert response.status_code == 200, response.text


def sign_up(client, name: str = "lakshan", password: str = "correct-horse-9", invite=None):
    body = {"name": name, "password": password}
    if invite:
        body["invite"] = invite
    return client.post("/api/register/password", json=body)


def test_first_account_owns_the_instance(client):
    response = sign_up(client)
    assert response.status_code == 200, response.text
    user = response.json()["user"]
    assert user["admin"] is True

    me = client.get("/api/me").json()["user"]
    assert me["id"] == user["id"]
    assert me["admin"] is True

    # A second account is neither admin nor owner.
    other = sign_up(client, "sam")
    assert other.status_code == 200
    assert other.json()["user"]["admin"] is False
    as_user(client)


def test_password_status_and_change(client):
    sign_up(client)
    status = client.get("/api/account/password").json()
    assert status["set"] is True
    assert status["name"] == "lakshan"
    assert status["passkeys"] == 0
    assert status["email"] is None

    # A wrong current password changes nothing.
    bad = client.post("/api/account/password", json={"next": "another-long-one", "current": "nope"})
    assert bad.status_code == 403

    short = client.post("/api/account/password", json={"next": "short", "current": "correct-horse-9"})
    assert short.status_code == 400
    assert short.json()["code"] == "too-short"

    ok = client.post(
        "/api/account/password", json={"next": "another-long-one", "current": "correct-horse-9"}
    )
    assert ok.status_code == 200
    assert ok.json() == {"ok": True}

    # The new password signs in, the old one does not.
    assert client.post("/api/login/password", json={"name": "lakshan", "password": "correct-horse-9"}).status_code == 401
    assert client.post("/api/login/password", json={"name": "lakshan", "password": "another-long-one"}).status_code == 200

    # Nothing else could sign this profile in, so the password cannot be removed.
    removed = client.request("DELETE", "/api/account/password", json={})
    assert removed.status_code == 400
    assert removed.json()["code"] == "last-method"


def test_address_is_set_proven_and_cleared(client):
    sign_up(client)
    assert client.post("/api/account/email", json={"email": "lakshan@example.com", "current": "nope"}).status_code == 403
    assert client.post("/api/account/email", json={"email": "not-an-address", "current": "correct-horse-9"}).status_code == 400

    ok = client.post(
        "/api/account/email",
        json={"email": "Lakshan@Example.com", "current": "correct-horse-9"},
    )
    assert ok.status_code == 200
    assert ok.json()["email"] == "lakshan@example.com"
    assert client.get("/api/account/password").json()["email"] == "lakshan@example.com"

    # The address signs in, as openGym's does.
    client.post("/api/logout")
    assert client.post("/api/login/password", json={"name": "lakshan@example.com", "password": "correct-horse-9"}).status_code == 200

    assert client.request("DELETE", "/api/account/email").json()["ok"] is True
    assert client.get("/api/account/password").json()["email"] is None


def test_tokens_are_shown_once_then_revoked(client):
    sign_up(client)
    listing = client.get("/api/tokens").json()
    assert listing["tokens"] == []
    assert [c["id"] for c in listing["categories"]] == [
        "workouts",
        "plans",
        "bodyweight",
        "measurements",
        "notes",
    ]

    made = client.post(
        "/api/tokens",
        json={"name": "Watch", "scopes": {"workouts": "apply", "notes": "view"}, "days": 30},
    )
    assert made.status_code == 200
    body = made.json()
    assert body["token"].startswith("fu_")
    assert len(body["tokens"]) == 1
    row = body["tokens"][0]
    assert row["name"] == "Watch"
    assert row["scopes"] == {"workouts": "apply", "notes": "view"}
    assert row["exp"] is not None
    # The secret itself is never listed again.
    assert "token" not in row

    # The token works as a credential on the merged API.
    header = {"Authorization": f"Bearer {body['token']}"}
    assert client.get("/api/v1/auth/me", headers=header).status_code == 200

    revoked = client.post("/api/tokens/revoke", json={"id": body["id"]})
    assert revoked.status_code == 200
    assert revoked.json()["revoked"] == 1
    assert revoked.json()["tokens"] == []
    assert client.get("/api/v1/auth/me", headers=header).status_code == 401


def test_admin_sees_one_row_per_profile(client):
    sign_up(client)
    sign_up(client, "sam")
    as_user(client)

    users = client.get("/api/admin/users")
    assert users.status_code == 200
    rows = users.json()["users"]
    assert [r["name"] for r in rows] == ["lakshan", "sam"]
    assert rows[0]["owner"] is True and rows[0]["admin"] is True
    assert rows[1]["admin"] is False and rows[1]["disabled"] is False
    assert rows[0]["workouts"] == 0

    # A non-admin gets nothing.
    as_user(client, "sam")
    assert client.get("/api/admin/users").status_code == 403
    as_user(client)


def test_disable_role_and_delete_guards(client):
    sign_up(client)
    sign_up(client, "sam")
    as_user(client)
    sam = next(r for r in client.get("/api/admin/users").json()["users"] if r["name"] == "sam")

    assert client.post("/api/admin/user/disable", json={"id": sam["id"], "disabled": True}).json()["disabled"] is True
    # A disabled account cannot sign in.
    assert client.post("/api/login/password", json={"name": "sam", "password": "correct-horse-9"}).status_code == 403
    assert client.post("/api/admin/user/role", json={"id": sam["id"], "admin": True}).status_code == 400
    client.post("/api/admin/user/disable", json={"id": sam["id"], "disabled": False})

    assert client.post("/api/admin/user/role", json={"id": sam["id"], "admin": True}).json()["admin"] is True
    # The owner cannot be demoted through the role switch, nor deleted.
    me = next(r for r in client.get("/api/admin/users").json()["users"] if r["name"] == "lakshan")
    assert client.post("/api/admin/user/role", json={"id": me["id"], "admin": False}).status_code == 400
    assert client.post("/api/admin/user/delete", json={"id": me["id"]}).status_code == 400
    # An admin cannot be deleted by another admin, only by the owner.
    assert client.post("/api/admin/user/delete", json={"id": sam["id"]}).status_code == 200


def test_invites_are_made_used_and_revoked(client):
    sign_up(client)
    made = client.post("/api/admin/invites/new", json={"note": "for Sam"})
    assert made.status_code == 200
    invite = made.json()["invite"]
    assert len(invite["code"]) == 16
    assert invite["note"] == "for Sam"

    listed = client.get("/api/admin/invites").json()
    assert [i["code"] for i in listed["invites"]] == [invite["code"]]
    assert listed["invite_only"] is False

    # A second code can be revoked while unused.
    spare = client.post("/api/admin/invites/new", json={}).json()["invite"]["code"]
    assert client.post("/api/admin/invites/revoke", json={"code": spare}).status_code == 200
    assert client.post("/api/admin/invites/revoke", json={"code": spare}).status_code == 404


def test_invite_only_needs_a_code(client, monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "invite_only", True)
    sign_up(client)  # the first account still gets in: the owner bootstraps the instance

    refused = client.post("/api/register/password", json={"name": "sam", "password": "correct-horse-9"})
    assert refused.status_code == 403, refused.text
    assert refused.json()["code"] == "invite"

    code = client.post("/api/admin/invites/new", json={}).json()["invite"]["code"]
    client.post("/api/logout")
    ok = client.post(
        "/api/register/password",
        json={"name": "sam", "password": "correct-horse-9", "invite": code},
    )
    assert ok.status_code == 200

    # The code is burned: a second use is refused.
    client.post("/api/logout")
    again = client.post(
        "/api/register/password",
        json={"name": "kim", "password": "correct-horse-9", "invite": code},
    )
    assert again.status_code == 403


def test_activity_log_records_what_happened(client):
    sign_up(client)
    client.post("/api/tokens", json={"name": "Watch", "scopes": {}, "days": 0})
    client.get("/api/admin/users")

    log = client.get("/api/admin/audit").json()
    actions = [e["action"] for e in log["events"]]
    assert "auth.register.ok" in actions
    assert "auth.token.create" in actions
    newest = log["events"][0]
    assert newest["userName"] == "lakshan"
    assert log["next"] is None or isinstance(log["next"], int)

    cleared = client.post("/api/admin/audit/clear").json()
    assert cleared["cleared"] >= 1
    # Clearing is itself an event: the log holds that one line and nothing before it.
    after = client.get("/api/admin/audit").json()["events"]
    assert [e["action"] for e in after] == ["admin.audit.clear"]


def test_recovery_code_for_a_locked_out_member(client):
    sign_up(client)
    sign_up(client, "sam")
    as_user(client)
    sam = next(r for r in client.get("/api/admin/users").json()["users"] if r["name"] == "sam")
    made = client.post("/api/admin/user/recovery", json={"id": sam["id"]})
    assert made.status_code == 200
    assert len(made.json()["code"]) == 16

    # The owner cannot make one for themselves: they are signed in.
    me = next(r for r in client.get("/api/admin/users").json()["users"] if r["name"] == "lakshan")
    assert client.post("/api/admin/user/recovery", json={"id": me["id"]}).json()["code"] == "self"


def test_the_watch_relay_says_nothing_is_paired(client):
    """openGym's client polls this while a page is open; a 404 there is console noise."""

    sign_up(client)
    answer = client.get("/api/watch/events")
    assert answer.status_code == 200
    assert answer.json() == {"events": [], "paired": 0, "seen": 0}

    client.cookies.clear()
    assert client.get("/api/watch/events").status_code == 401


def test_sign_out_everywhere_ends_every_session_and_the_cookie(client):
    """Settings → Account → sign out everywhere: the route openGym's client calls."""

    sign_up(client)
    assert client.get("/api/me").status_code == 200
    out = client.post("/api/logout/all", json={})
    assert out.status_code == 200
    assert out.json()["ended"] >= 1
    assert client.get("/api/me").status_code == 401


def test_a_password_reset_code_sets_the_password_and_signs_in(client):
    """Settings -> Admin -> password reset hands out a code; the sign-in screen spends it."""

    sign_up(client, "owner", "correct-horse-9")
    client.post("/api/logout", json={})
    sign_up(client, "mira", "another-horse-9")
    client.post("/api/logout", json={})
    back = client.post("/api/login/password", json={"name": "owner", "password": "correct-horse-9"})
    assert back.status_code == 200, back.text
    users = client.get("/api/admin/users").json()["users"]
    mira = next(u for u in users if u["name"] == "mira")
    code = client.post("/api/admin/user/password-reset", json={"id": mira["id"]}).json()["code"]

    client.post("/api/logout", json={})
    wrong = client.post("/api/login/password-reset", json={"name": "mira", "code": "NOPE", "next": "brand-new-pass"})
    assert wrong.status_code == 400 and wrong.json()["code"] == "code"
    short = client.post("/api/login/password-reset", json={"name": "mira", "code": code, "next": "short"})
    assert short.status_code == 400 and short.json()["code"] == "too-short"

    done = client.post("/api/login/password-reset", json={"name": "mira", "code": code, "next": "brand-new-pass"})
    assert done.status_code == 200, done.text
    assert done.json()["user"]["name"] == "mira"
    # Signed in by the reset, and the code is spent.
    assert client.get("/api/me").status_code == 200
    again = client.post("/api/login/password-reset", json={"name": "mira", "code": code, "next": "another-pass-1"})
    assert again.status_code == 400


def test_a_member_can_delete_their_own_account_but_the_owner_cannot(client):
    """Settings -> Delete my account: the name typed back plus the password, nothing less."""

    sign_up(client, "owner", "correct-horse-9")
    client.post("/api/logout", json={})
    sign_up(client, "mira", "another-horse-9")
    assert client.get("/api/me").json()["user"]["name"] == "mira"

    assert client.post("/api/account/delete", json={"name": "nope", "password": "another-horse-9"}).json()["code"] == "name"
    assert client.post("/api/account/delete", json={"name": "mira"}).json()["code"] == "proof"
    assert client.post("/api/account/delete", json={"name": "mira", "password": "wrong-one"}).json()["code"] == "proof"
    # The app's ProveOwner step sends the password as "current", the same field every other
    # "confirm it is you" call uses. The route read only "password", so the screen's delete went
    # out with no proof and was refused: this is that regression, pinned.
    assert client.post("/api/account/delete", json={"name": "mira", "current": "wrong-one"}).json()["code"] == "proof"

    done = client.post("/api/account/delete", json={"name": "mira", "current": "another-horse-9"})
    assert done.status_code == 200, done.text
    assert client.get("/api/me").status_code == 401
    gone = client.post("/api/login/password", json={"name": "mira", "password": "another-horse-9"})
    assert gone.status_code == 403 and gone.json()["code"] == "disabled"

    # The owner is the instance's way in, so it hands the role on first.
    back = client.post("/api/login/password", json={"name": "owner", "password": "correct-horse-9"})
    assert back.status_code == 200, back.text
    refused = client.post("/api/account/delete", json={"name": "owner", "password": "correct-horse-9"})
    assert refused.status_code == 400 and refused.json()["code"] == "owner"

"""Every way in: name or e-mail with a password, a passkey, or the provider.

The merged app has to take what either upstream takes. openGym signs in with a
name, Endurain with an e-mail address, and both with a passkey; this checks the
server accepts all of them and advertises the ones that need telling.
"""

from __future__ import annotations

from tests.conftest import register, web_login

FORM = {"X-Client-Type": "web", "Origin": "http://localhost:5173"}


def test_an_account_can_sign_in_with_its_e_mail_address(client):
    register(client, username="lakshan")
    made = client.post(
        "/api/v1/auth/register",
        json={"username": "runner", "email": "runner@example.com", "password": "correct-horse-9"},
    )
    assert made.status_code == 201, made.text

    answer = client.post(
        "/api/v1/auth/login",
        data={"username": "runner@example.com", "password": "correct-horse-9"},
        headers=FORM,
    )
    assert answer.status_code == 200, answer.text
    assert answer.json()["access_token"]


def test_the_address_is_matched_whatever_its_case(client):
    client.post(
        "/api/v1/auth/register",
        json={"username": "runner", "email": "Runner@Example.com", "password": "correct-horse-9"},
    )
    answer = client.post(
        "/api/v1/auth/login",
        data={"username": "runner@example.COM", "password": "correct-horse-9"},
        headers=FORM,
    )
    assert answer.status_code == 200, answer.text


def test_a_name_still_signs_in(client):
    register(client, username="lakshan")
    assert web_login(client)


def test_the_wrong_password_is_still_refused(client):
    register(client, username="lakshan")
    answer = client.post(
        "/api/v1/auth/login",
        data={"username": "lakshan", "password": "not-the-password"},
        headers=FORM,
    )
    assert answer.status_code == 401


def test_open_gym_s_own_screen_takes_either(client):
    client.post(
        "/api/v1/auth/register",
        json={"username": "runner", "email": "runner@example.com", "password": "correct-horse-9"},
    )
    by_name = client.post("/api/login/password", json={"name": "runner", "password": "correct-horse-9"})
    assert by_name.status_code == 200, by_name.text
    by_mail = client.post("/api/login/password", json={"name": "runner@example.com", "password": "correct-horse-9"})
    assert by_mail.status_code == 200, by_mail.text


def test_the_server_says_password_login_is_on(client):
    assert client.get("/api/config").json()["password_login"] is True


def test_a_passkey_ceremony_can_be_started(client):
    register(client, username="lakshan")
    answer = client.post("/api/login/options", json={})
    assert answer.status_code == 200, answer.text
    body = answer.json()
    # openGym's client posts these straight into navigator.credentials.get().
    assert body["cid"]
    assert body["options"]["challenge"]
    assert body["options"]["rpId"]


def test_the_provider_is_advertised_only_when_it_is_configured(client):
    assert "oidc" not in client.get("/api/config").json()

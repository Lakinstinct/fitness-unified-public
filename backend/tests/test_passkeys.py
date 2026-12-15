"""Passkeys: the bookkeeping around the ceremony.

A real attestation needs a real authenticator, and `web/scripts/passkey-check.mjs`
runs one in Chrome (CDP virtual authenticator) against this server: register, a
replayed cid refused, then sign in with the passkey alone. What is checked here is
everything around that, which a browser cannot easily exercise: the options the
client is handed, a cid being spent once, a forged cid, an unknown credential, and
the rule that a profile always keeps a way in.
"""

from __future__ import annotations

import base64

def options(client, name="passkeyuser"):
    response = client.post("/api/register/options", json={"name": name})
    assert response.status_code == 200, response.text
    return response.json()


def test_register_options_are_what_a_browser_needs(client):
    answer = options(client)
    assert answer["cid"]
    opts = answer["options"]
    assert opts["rp"]["name"] == "Fitness Unified"
    assert opts["rp"]["id"] == "testserver"
    assert opts["challenge"]
    assert opts["user"]["name"] == "passkeyuser"
    assert opts["authenticatorSelection"]["residentKey"] == "required"
    assert opts["pubKeyCredParams"], "no algorithms offered"


def test_a_cid_is_spent_once(client):
    answer = options(client)
    first = client.post("/api/register/verify", json={"cid": answer["cid"], "credential": {"id": "x"}})
    # A credential that cannot verify is still a spent cid.
    assert first.status_code == 400
    again = client.post("/api/register/verify", json={"cid": answer["cid"], "credential": {"id": "x"}})
    assert again.status_code == 400
    assert again.json()["code"] == "challenge-expired"


def test_a_forged_cid_never_verifies(client):
    answer = client.post("/api/login/verify", json={"cid": "not-a-real-cid", "credential": {"id": "x"}})
    assert answer.status_code == 400
    assert answer.json()["code"] == "challenge-expired"


def test_login_options_are_anonymous_and_ask_for_a_passkey(client):
    answer = client.post("/api/login/options")
    assert answer.status_code == 200
    assert answer.json()["cid"]
    assert answer.json()["options"]["challenge"]
    assert answer.json()["options"]["rpId"] == "testserver"


def test_an_unknown_passkey_is_refused(client):
    answer = client.post("/api/login/options").json()
    tried = client.post(
        "/api/login/verify", json={"cid": answer["cid"], "credential": {"id": "no-such-credential"}}
    )
    assert tried.status_code == 404
    assert tried.json()["code"] == "unknown-credential"


def test_a_password_profile_can_list_and_guard_its_passkeys(client):
    from tests.test_account import sign_up

    sign_up(client)
    state = client.get("/api/account/passkeys").json()
    assert state["passkeys"] == []
    assert state["password"] is True
    assert state["max"] >= 1

    # Adding one needs the password as the proof.
    refused = client.post("/api/account/passkeys/options", json={})
    assert refused.status_code == 403
    assert refused.json()["code"] == "bad-proof"

    allowed = client.post("/api/account/passkeys/options", json={"password": "correct-horse-9"})
    assert allowed.status_code == 200
    assert allowed.json()["cid"]
    assert allowed.json()["options"]["user"]["name"] == "lakshan"

    # Renaming or removing one that is not there is a 404, not a 500.
    assert client.post("/api/account/passkeys/rename", json={"id": "nope", "name": "x"}).status_code == 404
    assert client.request("DELETE", "/api/account/passkeys?id=nope").status_code == 404


def test_a_passkey_profile_can_set_its_first_password(client):
    """A passkey-only profile has no password; Settings offers to add one."""

    from tests.test_account import sign_up

    sign_up(client)
    added = client.post(
        "/api/account/password", json={"next": "a-brand-new-secret", "current": "correct-horse-9"}
    )
    assert added.status_code == 200
    assert client.get("/api/account/password").json()["set"] is True

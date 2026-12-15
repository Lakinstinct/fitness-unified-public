"""Sign in with an identity provider, against a provider that really signs tokens.

The stub here is an IdP in miniature: it publishes a discovery document and a JWKS,
answers the token endpoint, and signs the id_token with a key made for the test. So
the server verifies a real signature rather than a mocked "yes".
"""

from __future__ import annotations

import json
import time
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

ISSUER = "https://idp.test"
CLIENT_ID = "fitness-unified"


@pytest.fixture()
def idp(monkeypatch):
    """A miniature identity provider, wired into the module's HTTP calls."""

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_pem = key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    jwk.update({"kid": "test-key", "use": "sig", "alg": "RS256"})

    document = {
        "issuer": ISSUER,
        "authorization_endpoint": f"{ISSUER}/authorize",
        "token_endpoint": f"{ISSUER}/token",
        "jwks_uri": f"{ISSUER}/jwks",
        "id_token_signing_alg_values_supported": ["RS256"],
    }
    seen: dict[str, object] = {"claims": {}, "form": {}}

    class Answer:
        def __init__(self, payload, status=200):
            self._payload = payload
            self.status_code = status

        def json(self):
            return self._payload

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(f"HTTP {self.status_code}")

    class Client:
        def get(self, url, **kwargs):
            if url.endswith("/.well-known/openid-configuration"):
                return Answer(document)
            if url.endswith("/jwks"):
                return Answer({"keys": [jwk]})
            raise RuntimeError(f"unexpected GET {url}")

        def post(self, url, data=None, headers=None, timeout=None):
            seen["form"] = dict(data or {})
            claims = {
                "iss": ISSUER,
                "aud": CLIENT_ID,
                "sub": "provider-subject-1",
                "email": "lakshan@example.com",
                "email_verified": True,
                "preferred_username": "lakshan",
                "nonce": seen.get("nonce"),
                "iat": int(time.time()),
                "exp": int(time.time()) + 300,
            }
            seen["claims"] = claims
            token = jwt.encode(claims, key, algorithm="RS256", headers={"kid": "test-key"})
            return Answer({"id_token": token, "access_token": "at"})

    import app.modules.opengym_compat.oidc as oidc_module

    monkeypatch.setattr(oidc_module, "_http", Client(), raising=False)
    # Both caches are module-level: a key from another test would fail verification
    # here, and the failure would look like a broken callback.
    oidc_module._DISCOVERY.clear()
    oidc_module._JWKS.clear()

    # The module uses httpx directly; point it at the stub.
    class FakeHttpx:
        @staticmethod
        def get(url, **kwargs):
            return Client().get(url, **kwargs)

        @staticmethod
        def post(url, **kwargs):
            return Client().post(url, **kwargs)

    monkeypatch.setattr(oidc_module, "_client_module", lambda: FakeHttpx, raising=False)
    return {"seen": seen, "document": document}


@pytest.fixture()
def configured(monkeypatch, idp):
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "oidc_issuer", ISSUER)
    monkeypatch.setattr(settings, "oidc_client_id", CLIENT_ID)
    monkeypatch.setattr(settings, "oidc_client_secret", "shhh")
    return settings


def test_the_sign_in_screen_is_told_about_the_provider(client, configured):
    body = client.get("/api/config").json()
    assert body["oidc"] == {"label": "SSO"}


def test_start_sends_the_browser_to_the_provider_with_pkce(client, configured):
    answer = client.get("/api/oidc/start", follow_redirects=False)
    assert answer.status_code == 303
    location = answer.headers["location"]
    assert location.startswith(f"{ISSUER}/authorize?")
    query = parse_qs(urlparse(location).query)
    assert query["client_id"] == [CLIENT_ID]
    assert query["code_challenge_method"] == ["S256"]
    assert query["state"][0]
    assert query["nonce"][0]


def test_a_callback_signs_the_profile_in_and_links_it(client, configured, idp):
    start = client.get("/api/oidc/start", follow_redirects=False)
    state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]
    nonce = parse_qs(urlparse(start.headers["location"]).query)["nonce"][0]
    idp["seen"]["nonce"] = nonce

    answer = client.get(f"/api/oidc/callback?code=abc&state={state}", follow_redirects=False)
    assert answer.status_code == 303
    assert answer.headers["location"].endswith("oidc=ok")

    me = client.get("/api/me")
    assert me.status_code == 200
    assert me.json()["user"]["name"] == "lakshan"
    assert idp["seen"]["form"]["code"] == "abc"
    assert idp["seen"]["form"]["client_secret"] == "shhh"


def test_a_state_that_was_never_issued_is_refused(client, configured):
    answer = client.get("/api/oidc/callback?code=abc&state=forged", follow_redirects=False)
    assert answer.headers["location"].endswith("oidc-error=state")
    assert client.get("/api/me").status_code == 401


def test_the_admin_panel_reports_the_provider(client, configured, idp):
    from tests.test_account import sign_up

    sign_up(client)
    state = client.get("/api/admin/oidc").json()
    assert state["issuer"] == ISSUER
    assert state["clientId"] == CLIENT_ID
    assert state["confidential"] is True
    assert state["reachable"] is True
    assert state["keys"] == 1
    assert state["algs"] == ["RS256"]
    assert state["redirectUri"].endswith("/api/oidc/callback")


def test_settings_can_attach_the_provider_to_the_profile_signed_in(client, configured, idp):
    from tests.test_account import sign_up

    sign_up(client)
    started = client.post("/api/oidc/link")
    assert started.status_code == 200
    assert started.json()["url"].endswith("/api/oidc/start?mode=link")

    redirect = client.get("/api/oidc/start?mode=link", follow_redirects=False)
    query = parse_qs(urlparse(redirect.headers["location"]).query)
    idp["seen"]["nonce"] = query["nonce"][0]
    answer = client.get(
        f"/api/oidc/callback?code=abc&state={query['state'][0]}", follow_redirects=False
    )
    assert answer.headers["location"].endswith("oidc=linked")
    # Still the same profile, and it keeps its own session.
    assert client.get("/api/me").json()["user"]["name"] == "lakshan"

    unlinked = client.post("/api/oidc/unlink")
    assert unlinked.json()["ok"] is True
    assert unlinked.json()["linked"] == 0


def test_unlinking_is_refused_when_the_provider_is_the_only_way_in(client, configured, idp):
    # A profile made by the provider has no password.
    start = client.get("/api/oidc/start", follow_redirects=False)
    query = parse_qs(urlparse(start.headers["location"]).query)
    idp["seen"]["nonce"] = query["nonce"][0]
    client.get(f"/api/oidc/callback?code=abc&state={query['state'][0]}", follow_redirects=False)
    assert client.get("/api/me").status_code == 200

    refused = client.post("/api/oidc/unlink")
    assert refused.json()["code"] == "last-way-in"


# ---------------------------------------------------------------- the phone's flow


def test_the_app_flow_comes_back_on_the_app_scheme(client, configured, idp):
    verifier = "v" * 43
    import hashlib

    challenge = __import__("base64").urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    astate = "a" * 20
    start = client.get(
        f"/api/oidc/start?mode=app&return=opengym://oidc&challenge={challenge}&astate={astate}",
        follow_redirects=False,
    )
    assert start.status_code == 303, start.text
    query = parse_qs(urlparse(start.headers["location"]).query)
    idp["seen"]["nonce"] = query["nonce"][0]

    back = client.get(
        f"/api/oidc/callback?code=abc&state={query['state'][0]}", follow_redirects=False
    )
    assert back.status_code == 303
    assert back.headers["location"].startswith("opengym://oidc?code=")
    assert f"astate={astate}" in back.headers["location"]

    code = parse_qs(urlparse(back.headers["location"]).query)["code"][0]
    redeemed = client.post("/api/oidc/app/redeem", json={"code": code, "verifier": verifier})
    assert redeemed.status_code == 200, redeemed.text
    body = redeemed.json()
    assert body["user"]["name"] == "lakshan"
    assert body["refresh_token"]
    # The token really is a session: it reads the merged API.
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {body['token']}"})
    assert me.status_code == 200, me.text


def test_the_handoff_is_single_use_and_needs_the_verifier(client, configured, idp):
    import base64
    import hashlib

    verifier = "w" * 43
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    start = client.get(
        f"/api/oidc/start?mode=app&return=opengym://oidc&challenge={challenge}&astate={'b' * 20}",
        follow_redirects=False,
    )
    query = parse_qs(urlparse(start.headers["location"]).query)
    idp["seen"]["nonce"] = query["nonce"][0]
    back = client.get(f"/api/oidc/callback?code=abc&state={query['state'][0]}", follow_redirects=False)
    code = parse_qs(urlparse(back.headers["location"]).query)["code"][0]

    wrong = client.post("/api/oidc/app/redeem", json={"code": code, "verifier": "x" * 43})
    assert wrong.status_code == 400
    assert wrong.json()["code"] == "oidc-invalid"
    # Spent by the failed attempt: a code that was presented is used up.
    again = client.post("/api/oidc/app/redeem", json={"code": code, "verifier": verifier})
    assert again.status_code == 400


def test_a_return_address_off_the_list_is_refused_before_anything_else(client, configured):
    answer = client.get(
        "/api/oidc/start?mode=app&return=https://evil.test/grab&challenge=" + "c" * 43 + "&astate=" + "d" * 20,
        follow_redirects=False,
    )
    assert answer.status_code == 400
    assert answer.json()["code"] == "oidc-return"


def test_bad_app_parameters_are_refused(client, configured):
    answer = client.get(
        "/api/oidc/start?mode=app&return=opengym://oidc&challenge=short&astate=short",
        follow_redirects=False,
    )
    assert answer.status_code == 400
    assert answer.json()["code"] == "oidc-app"

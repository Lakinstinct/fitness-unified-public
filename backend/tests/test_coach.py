"""The Coach proxy: openGym's service behind our session, and never exposed."""

from __future__ import annotations

import httpx
import pytest

from app.modules.opengym_compat import coach as coach_module
from tests.test_account import sign_up


def test_without_a_service_the_answer_is_openGyms_own_off(client):
    sign_up(client)
    answer = client.get("/api/coach/status")
    assert answer.status_code == 503
    assert answer.json() == {"error": "the Coach is not set up on this instance", "code": "off"}


def test_the_proxy_needs_a_session(client, monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "coach_url", "http://coach.test")
    monkeypatch.setattr(settings, "coach_secret", "s3cret")
    client.cookies.clear()
    assert client.get("/api/coach/status").status_code == 401


def test_the_service_is_called_with_the_session_and_the_secret(client, monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "coach_url", "http://coach.test")
    monkeypatch.setattr(settings, "coach_secret", "s3cret")

    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["secret"] = request.headers.get("x-fu-secret")
        seen["user"] = request.headers.get("x-fu-user")
        seen["admin"] = request.headers.get("x-fu-admin")
        seen["body"] = request.content.decode() if request.content else ""
        return httpx.Response(200, json={"ok": True, "job": {"id": "j1"}})

    monkeypatch.setattr(
        coach_module, "_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler))
    )

    sign_up(client)
    answer = client.post("/api/coach/ask", json={"text": "how am I doing?"})
    assert answer.status_code == 200
    assert answer.json()["job"]["id"] == "j1"
    assert seen["url"].endswith("/api/coach/ask")
    assert seen["secret"] == "s3cret"
    assert seen["admin"] == "1"  # the first account is the owner and an admin
    assert "how am I doing?" in seen["body"]
    assert seen["user"]


def test_a_service_that_is_down_says_so_in_the_apps_own_words(client, monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "coach_url", "http://coach.test")
    monkeypatch.setattr(settings, "coach_secret", "s3cret")

    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    monkeypatch.setattr(
        coach_module, "_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(boom))
    )

    sign_up(client)
    answer = client.get("/api/coach/status")
    assert answer.status_code == 503
    assert answer.json()["code"] == "off"


def test_config_advertises_the_coach_only_when_a_service_answers(client, monkeypatch):
    """openGym's client shows the Coach only when /api/config carries it."""

    from app.core.config import get_settings

    settings = get_settings()
    sign_up(client)

    # No service: the key is absent, so the app looks as it did without a Coach.
    assert "coach" not in client.get("/api/config").json()

    monkeypatch.setattr(settings, "coach_url", "http://coach.test")
    monkeypatch.setattr(settings, "coach_secret", "s3cret")

    import types

    import app.modules.opengym_compat.routes as routes_module

    class FakeResponse:
        status_code = 200

        @staticmethod
        def json():
            return {"coach": {"enabled": True, "provider": "ollama", "providerLabel": "Ollama"}}

    def fake_get(url, headers, timeout):
        assert url.endswith("/api/coach/public-config")
        assert headers["x-fu-secret"] == "s3cret"
        return FakeResponse()

    monkeypatch.setattr(routes_module, "_coach_http_get", fake_get)
    body = client.get("/api/config").json()
    assert body["coach"]["provider"] == "ollama"


def test_a_coach_service_that_is_down_leaves_the_key_out(client, monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "coach_url", "http://coach.test")
    monkeypatch.setattr(settings, "coach_secret", "s3cret")

    import types

    import app.modules.opengym_compat.routes as routes_module

    def boom(url, headers, timeout):
        raise RuntimeError("refused")

    monkeypatch.setattr(routes_module, "_coach_http_get", boom)
    sign_up(client)
    assert "coach" not in client.get("/api/config").json()


def test_a_coach_url_without_a_secret_refuses_to_start(monkeypatch):
    """A silent 401 from the service looks like a missing feature, not a missing setting."""

    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "coach_url", "http://coach.test")
    monkeypatch.setattr(settings, "coach_secret", "")
    from app.main import check_configuration

    with pytest.raises(RuntimeError) as problem:
        check_configuration()
    assert "FU_COACH_SECRET" in str(problem.value)


def test_a_secret_without_a_url_only_warns(monkeypatch, caplog):
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "coach_url", "")
    monkeypatch.setattr(settings, "coach_secret", "s3cret")
    from app.main import check_configuration

    check_configuration()  # no exception: no Coach is a valid instance

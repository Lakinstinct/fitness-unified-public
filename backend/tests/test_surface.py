"""Every route answers, signed in and signed out: no 500s on the surface.

This is the net under a wide change set. Twenty routers were added to this backend
in one round, each with its own tests, and the failure this catches is the one those
tests cannot: a route that is wired to nothing, a dependency that blows up on a
missing row, a path that collides with another. It walks the whole GET surface twice
- signed in and signed out - and insists that nothing answers 500.
"""

from __future__ import annotations

import re
import uuid

import pytest

from tests.test_account import sign_up

# A value per parameter name. Anything not listed gets a uuid, which is the most
# common shape and the one a handler must cope with when the row does not exist.
SAMPLES = {
    "digest": "0" * 64,
    "token": "not-a-real-token",
    "path": "status",
    "id": str(uuid.uuid4()),
    "activity_id": str(uuid.uuid4()),
    "gear_id": str(uuid.uuid4()),
    "goal_id": str(uuid.uuid4()),
    "session_id": str(uuid.uuid4()),
    "job_id": str(uuid.uuid4()),
    "user_id": str(uuid.uuid4()),
    "stream_type": "heart_rate",
    "key": "nope",
}

# Routes that legitimately leave the process (a redirect to a provider) or that
# need a body. Their own tests cover them.
SKIP = {
    "/api/oidc/start",
    "/api/oidc/callback",
    "/api/calendar.ics",
}


def _concrete(path: str) -> str:
    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if ":" in name:
            name = name.split(":")[0]
        return SAMPLES.get(name, str(uuid.uuid4()))

    return re.sub(r"\{([^}]+)\}", replace, path)


def _get_routes(client):
    from app.main import app

    seen = set()
    for route in app.routes:
        path = getattr(route, "path", None)
        methods = getattr(route, "methods", None)
        if not path or not methods or "GET" not in methods:
            continue
        if path in SKIP or path.startswith("/api/v1/auth/") and "{session_id}" in path:
            continue
        if "{" in path:
            path = _concrete(path)
        if path in seen:
            continue
        seen.add(path)
        yield path


def test_no_get_route_answers_500_when_signed_out(client):
    broken = []
    for path in _get_routes(client):
        answer = client.get(path)
        if answer.status_code >= 500:
            broken.append((path, answer.status_code, answer.text[:200]))
    assert not broken, broken


def test_no_get_route_answers_500_when_signed_in(client):
    sign_up(client)
    broken = []
    for path in _get_routes(client):
        answer = client.get(path)
        if answer.status_code >= 500:
            broken.append((path, answer.status_code, answer.text[:200]))
    assert not broken, broken

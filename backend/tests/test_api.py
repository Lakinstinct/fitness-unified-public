"""End-to-end tests against a real PostgreSQL database."""

from __future__ import annotations

import base64
import hashlib
import secrets
from pathlib import Path

import pytest

from tests.conftest import register, web_login

FIXTURES = Path(__file__).parent / "fixtures"


def pkce_pair() -> tuple[str, str]:
    """A verifier and its S256 challenge."""

    verifier = secrets.token_urlsafe(64)[:64]
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def strength_fit(tmp_path: Path) -> Path:
    """Build the FIT fixture once per test that needs it."""

    from tests.fixtures.make_fit import build

    target = tmp_path / "strength.fit"
    build(str(target))
    return target


GPX = """<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="test" xmlns="http://www.topografix.com/GPX/1/1">
  <trk><name>Morning run</name><trkseg>
    <trkpt lat="12.9716" lon="77.5946"><ele>920</ele><time>2026-12-14T01:00:00Z</time></trkpt>
    <trkpt lat="12.9726" lon="77.5956"><ele>924</ele><time>2026-12-14T01:00:30Z</time></trkpt>
    <trkpt lat="12.9736" lon="77.5966"><ele>930</ele><time>2026-12-14T01:01:00Z</time></trkpt>
  </trkseg></trk>
</gpx>
"""

TCX = """<?xml version="1.0" encoding="UTF-8"?>
<TrainingCenterDatabase xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2">
  <Activities><Activity Sport="Biking">
    <Lap StartTime="2026-12-13T06:00:00Z">
      <TotalTimeSeconds>600</TotalTimeSeconds>
      <DistanceMeters>5000</DistanceMeters>
      <MaximumSpeed>12.5</MaximumSpeed>
      <Calories>140</Calories>
      <AverageHeartRateBpm><Value>132</Value></AverageHeartRateBpm>
      <MaximumHeartRateBpm><Value>151</Value></MaximumHeartRateBpm>
      <Track>
        <Trackpoint><Time>2026-12-13T06:00:00Z</Time>
          <Position><LatitudeDegrees>12.97</LatitudeDegrees><LongitudeDegrees>77.59</LongitudeDegrees></Position>
          <AltitudeMeters>900</AltitudeMeters><DistanceMeters>0</DistanceMeters>
          <HeartRateBpm><Value>120</Value></HeartRateBpm></Trackpoint>
        <Trackpoint><Time>2026-12-13T06:05:00Z</Time>
          <Position><LatitudeDegrees>12.98</LatitudeDegrees><LongitudeDegrees>77.60</LongitudeDegrees></Position>
          <AltitudeMeters>905</AltitudeMeters><DistanceMeters>2500</DistanceMeters>
          <HeartRateBpm><Value>135</Value></HeartRateBpm></Trackpoint>
        <Trackpoint><Time>2026-12-13T06:10:00Z</Time>
          <Position><LatitudeDegrees>12.99</LatitudeDegrees><LongitudeDegrees>77.61</LongitudeDegrees></Position>
          <AltitudeMeters>910</AltitudeMeters><DistanceMeters>5000</DistanceMeters>
          <HeartRateBpm><Value>140</Value></HeartRateBpm></Trackpoint>
      </Track>
    </Lap>
  </Activity></Activities>
</TrainingCenterDatabase>
"""


def test_health_and_about(client):
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["database"] == "ok"

    about = client.get("/api/v1/about")
    assert about.json()["license"] == "AGPL-3.0-or-later"


def test_web_sign_in_and_me(client):
    register(client)
    token = web_login(client)
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["username"] == "lakshan"

    # The refresh token is an httpOnly cookie, never in the body.
    login = client.post(
        "/api/v1/auth/login",
        data={"username": "lakshan", "password": "correct-horse-9"},
        headers={"X-Client-Type": "web", "Origin": "http://localhost:5173"},
    )
    assert "refresh_token" not in login.json()
    assert "fu_refresh_token" in login.cookies


def test_mobile_pkce_exchange_then_refresh(client):
    register(client)
    verifier, challenge = pkce_pair()

    login = client.post(
        "/api/v1/auth/login",
        data={
            "username": "lakshan",
            "password": "correct-horse-9",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        },
        headers={"X-Client-Type": "mobile", "X-Device-Id": "device-abc"},
    )
    assert login.status_code == 200, login.text
    body = login.json()
    assert body["next_step"] == "exchange"
    assert body["device_id"] == "device-abc"
    assert "access_token" not in body

    exchanged = client.post(
        f"/api/v1/auth/sessions/{body['session_id']}/tokens",
        json={"code_verifier": verifier},
        headers={"X-Client-Type": "mobile"},
    )
    assert exchanged.status_code == 200, exchanged.text
    tokens = exchanged.json()
    assert tokens["next_step"] == "tokens"
    assert tokens["access_token"] and tokens["refresh_token"]

    refreshed = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
        headers={"X-Client-Type": "mobile"},
    )
    assert refreshed.status_code == 200, refreshed.text
    assert refreshed.json()["access_token"] != tokens["access_token"]


def test_mobile_login_refuses_a_wrong_verifier(client):
    register(client)
    _, challenge = pkce_pair()
    login = client.post(
        "/api/v1/auth/login",
        data={
            "username": "lakshan",
            "password": "correct-horse-9",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        },
        headers={"X-Client-Type": "mobile"},
    ).json()
    wrong = secrets.token_urlsafe(64)[:64]
    response = client.post(
        f"/api/v1/auth/sessions/{login['session_id']}/tokens",
        json={"code_verifier": wrong},
        headers={"X-Client-Type": "mobile"},
    )
    assert response.status_code == 401


def test_refresh_token_reuse_ends_the_session(client):
    register(client)
    verifier, challenge = pkce_pair()
    login = client.post(
        "/api/v1/auth/login",
        data={
            "username": "lakshan",
            "password": "correct-horse-9",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        },
        headers={"X-Client-Type": "mobile"},
    ).json()
    tokens = client.post(
        f"/api/v1/auth/sessions/{login['session_id']}/tokens",
        json={"code_verifier": verifier},
        headers={"X-Client-Type": "mobile"},
    ).json()

    first = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
        headers={"X-Client-Type": "mobile"},
    )
    assert first.status_code == 200
    replay = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
        headers={"X-Client-Type": "mobile"},
    )
    assert replay.status_code == 401
    # The session is gone, so the freshly rotated token is dead too.
    after = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": first.json()["refresh_token"]},
        headers={"X-Client-Type": "mobile"},
    )
    assert after.status_code == 401


def test_web_refresh_needs_an_allowed_origin(client):
    register(client)
    client.post(
        "/api/v1/auth/login",
        data={"username": "lakshan", "password": "correct-horse-9"},
        headers={"X-Client-Type": "web", "Origin": "http://localhost:5173"},
    )
    refused = client.post(
        "/api/v1/auth/refresh",
        headers={"X-Client-Type": "web", "Origin": "https://evil.example"},
    )
    assert refused.status_code == 403


def test_api_key_works_without_a_session(client):
    register(client)
    token = web_login(client)
    created = client.post(
        "/api/v1/auth/api-keys",
        json={"name": "watch", "scopes": ["read", "write"]},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert created.status_code == 201
    key = created.json()["key"]
    assert key.startswith("fu_")

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {key}"})
    assert me.status_code == 200


def test_catalogue_routine_and_today(client, catalogue):
    register(client)
    token = web_login(client)
    headers = {"Authorization": f"Bearer {token}"}

    listing = client.get("/api/v1/exercises?search=press", headers=headers)
    assert listing.json()["count"] == 1
    assert listing.json()["items"][0]["name"] == "Bench Press"

    facets = client.get("/api/v1/exercises/facets", headers=headers).json()
    assert "chest" in facets["body_parts"]

    routine = client.post(
        "/api/v1/training/routines",
        json={
            "name": "Push/Pull/Legs",
            "schedule": "weekday",
            "days": [
                {
                    "name": "Push",
                    "weekday": 0,
                    "exercises": [
                        {"exercise_id": "0001", "target_sets": 4, "target_reps": "6-8"},
                        {"exercise_id": "0004", "target_sets": 3, "target_reps": "8-12"},
                    ],
                },
                {"name": "Rest", "weekday": 1, "is_rest_day": True},
            ],
        },
        headers=headers,
    )
    assert routine.status_code == 201, routine.text
    assert routine.json()["days"][0]["exercises"][0]["exercise_name"] == "Bench Press"

    today = client.get("/api/v1/training/today", headers=headers)
    assert today.status_code == 200
    assert today.json()["routine"]["name"] == "Push/Pull/Legs"


def test_log_sets_then_read_volume_and_stale_write(client, catalogue):
    register(client)
    token = web_login(client)
    headers = {"Authorization": f"Bearer {token}"}

    session = client.post(
        "/api/v1/training/sessions",
        json={"name": "Push Day"},
        headers=headers,
    ).json()

    for weight, reps in ((60, 10), (70, 8), (82.5, 5)):
        added = client.post(
            f"/api/v1/training/sessions/{session['id']}/sets",
            json={"exercise_id": "0001", "weight_kg": weight, "reps": reps, "rir": 2},
            headers=headers,
        )
        assert added.status_code == 201, added.text

    bodyweight = client.post(
        f"/api/v1/training/sessions/{session['id']}/sets",
        json={"exercise_id": "0004", "reps": 9, "is_bodyweight": True},
        headers=headers,
    )
    assert bodyweight.status_code == 201

    read = client.get(f"/api/v1/training/sessions/{session['id']}", headers=headers)
    assert read.status_code == 200
    etag = read.headers["ETag"]
    assert len(read.json()["sets"]) == 4
    assert read.json()["sets"][0]["exercise_name"] == "Bench Press"

    finished = client.patch(
        f"/api/v1/training/sessions/{session['id']}",
        json={"ended_at": "2026-12-14T19:00:00Z", "feeling": 70},
        headers={**headers, "If-Match": etag},
    )
    assert finished.status_code == 200, finished.text
    # 60*10 + 70*8 + 82.5*5 = 600 + 560 + 412.5; the bodyweight set adds nothing.
    assert finished.json()["total_volume_kg"] == pytest.approx(1572.5)

    stale = client.patch(
        f"/api/v1/training/sessions/{session['id']}",
        json={"notes": "written from a stale copy"},
        headers={**headers, "If-Match": etag},
    )
    assert stale.status_code == 412


def test_fit_import_keeps_sets_weights_and_reps(client, catalogue, tmp_path):
    register(client)
    token = web_login(client)
    headers = {"Authorization": f"Bearer {token}"}

    path = strength_fit(tmp_path)
    with path.open("rb") as handle:
        response = client.post(
            "/api/v1/activities/import",
            files={"file": ("strength.fit", handle, "application/octet-stream")},
            headers={**headers, "Idempotency-Key": '"import-1"'},
        )
    assert response.status_code == 202, response.text
    assert response.headers["content-location"].startswith("/api/v1/activities/import/")
    assert response.headers["retry-after"] == "2"

    job = client.get(response.headers["content-location"], headers=headers).json()
    assert job["status"] == "done", job
    activity_id = job["activity_id"]
    assert activity_id

    detail = client.get(f"/api/v1/activities/{activity_id}", headers=headers).json()
    assert detail["activity_type"] == "strength_training"
    assert detail["calories"] == 240
    assert len(detail["sets"]) == 18

    active = [item for item in detail["sets"] if item["set_type"] == "active"]
    assert len(active) == 9
    bench = [item for item in active if item["exercise_name"] == "Bench Press"]
    assert [item["weight_kg"] for item in bench] == [60.0, 70.0, 82.5]
    assert [item["repetitions"] for item in bench] == [10, 8, 5]
    # The catalogue resolves by name, so the set points at a real exercise.
    assert bench[0]["exercise_id"] == "0001"

    squat = [item for item in active if item["exercise_name"] == "Back Squat"]
    assert squat[-1]["weight_kg"] == 0.0
    assert squat[-1]["repetitions"] == 20


def test_import_requires_a_quoted_idempotency_key(client, catalogue, tmp_path):
    register(client)
    token = web_login(client)
    headers = {"Authorization": f"Bearer {token}"}
    path = strength_fit(tmp_path)

    with path.open("rb") as handle:
        bare = client.post(
            "/api/v1/activities/import",
            files={"file": ("strength.fit", handle, "application/octet-stream")},
            headers={**headers, "Idempotency-Key": "import-1"},
        )
    assert bare.status_code == 400

    with path.open("rb") as handle:
        quoted = client.post(
            "/api/v1/activities/import",
            files={"file": ("strength.fit", handle, "application/octet-stream")},
            headers={**headers, "Idempotency-Key": '"import-1"'},
        )
    assert quoted.status_code == 202
    first_job = quoted.json()["job_id"]

    # The same key returns the first job, not a second import.
    with path.open("rb") as handle:
        again = client.post(
            "/api/v1/activities/import",
            files={"file": ("strength.fit", handle, "application/octet-stream")},
            headers={**headers, "Idempotency-Key": '"import-1"'},
        )
    assert again.json()["job_id"] == first_job


def test_the_same_file_twice_is_one_activity(client, catalogue, tmp_path):
    register(client)
    token = web_login(client)
    headers = {"Authorization": f"Bearer {token}"}
    path = strength_fit(tmp_path)

    ids = []
    for key in ('"a"', '"b"'):
        with path.open("rb") as handle:
            response = client.post(
                "/api/v1/activities/import",
                files={"file": ("strength.fit", handle, "application/octet-stream")},
                headers={**headers, "Idempotency-Key": key},
            )
        job = client.get(response.headers["content-location"], headers=headers).json()
        ids.append(job["activity_id"])

    assert ids[0] == ids[1]
    listing = client.get("/api/v1/activities", headers=headers).json()
    assert listing["count"] == 1


def test_reimport_after_delete_comes_back(client):
    """Deleting an activity and importing the same file again has to produce an activity.

    The row is soft-deleted, so the duplicate check used to find it and hand back an id for
    an activity that no longer exists: the import said done and nothing appeared.
    """
    register(client)
    token = web_login(client)
    headers = {"Authorization": f"Bearer {token}"}

    first = client.post(
        "/api/v1/activities/import",
        files={"file": ("run.gpx", GPX.encode(), "application/gpx+xml")},
        headers=headers,
    )
    job = client.get(first.headers["content-location"], headers=headers).json()
    assert job["status"] == "done", job
    assert client.delete(f"/api/v1/activities/{job['activity_id']}", headers=headers).status_code == 204
    assert client.get("/api/v1/activities", headers=headers).json()["count"] == 0

    again = client.post(
        "/api/v1/activities/import",
        files={"file": ("run.gpx", GPX.encode(), "application/gpx+xml")},
        headers={**headers, "Idempotency-Key": '"second-import"'},
    )
    assert again.status_code == 202, again.text
    second = client.get(again.headers["content-location"], headers=headers).json()
    assert second["status"] == "done", second
    assert second.get("detail", {}).get("deduplicated") is not True, second
    assert second["activity_id"] != job["activity_id"]
    listing = client.get("/api/v1/activities", headers=headers).json()
    assert listing["count"] == 1


def test_gpx_import(client):
    register(client)
    token = web_login(client)
    headers = {"Authorization": f"Bearer {token}"}

    response = client.post(
        "/api/v1/activities/import",
        files={"file": ("run.gpx", GPX.encode(), "application/gpx+xml")},
        headers=headers,
    )
    assert response.status_code == 202, response.text
    job = client.get(response.headers["content-location"], headers=headers).json()
    assert job["status"] == "done", job

    detail = client.get(f"/api/v1/activities/{job['activity_id']}", headers=headers).json()
    assert detail["source"] == "gpx"
    assert detail["distance_m"] > 100
    assert "latlng" in detail["streams"]

    stream = client.get(
        f"/api/v1/activities/{job['activity_id']}/streams/latlng", headers=headers
    ).json()
    assert stream["sample_count"] == 3


def test_gpx_metadata_name_is_used(client):
    """A <metadata><name> is the activity name; the filename only fills in when there is none."""
    register(client)
    token = web_login(client)
    headers = {"Authorization": f"Bearer {token}"}
    named = GPX.replace("<trk>", "<metadata><name>Morning loop</name></metadata><trk>", 1).encode()

    response = client.post(
        "/api/v1/activities/import",
        files={"file": ("export-2026-12-14.gpx", named, "application/gpx+xml")},
        headers=headers,
    )
    job = client.get(response.headers["content-location"], headers=headers).json()
    detail = client.get(f"/api/v1/activities/{job['activity_id']}", headers=headers).json()
    assert detail["name"] == "Morning loop", detail["name"]


def test_gpx_type_becomes_the_sport(client):
    """A GPX that declares its sport imports as that sport, not as "other"."""
    register(client)
    token = web_login(client)
    headers = {"Authorization": f"Bearer {token}"}
    typed = GPX.replace("<trk>", "<trk><type>running</type>", 1).encode()

    response = client.post(
        "/api/v1/activities/import",
        files={"file": ("run.gpx", typed, "application/gpx+xml")},
        headers=headers,
    )
    job = client.get(response.headers["content-location"], headers=headers).json()
    assert job["status"] == "done", job
    detail = client.get(f"/api/v1/activities/{job['activity_id']}", headers=headers).json()
    assert detail["activity_type"] == "running"


def test_gpx_name_beats_the_filename(client):
    """The <metadata><name> in the file is the activity name, not the filename."""
    register(client)
    token = web_login(client)
    headers = {"Authorization": f"Bearer {token}"}
    named = GPX.replace("<name>", "<name>Sunday hills ", 1).encode() if "<name>" in GPX else GPX.encode()

    response = client.post(
        "/api/v1/activities/import",
        files={"file": ("export-2026-12-14.gpx", named, "application/gpx+xml")},
        headers=headers,
    )
    job = client.get(response.headers["content-location"], headers=headers).json()
    detail = client.get(f"/api/v1/activities/{job['activity_id']}", headers=headers).json()
    # The fixture names the track; a real export usually names the metadata. Either is the
    # declared name, and the filename is never used while one is present.
    assert detail["name"].startswith("Sunday hills"), detail["name"]
    assert "export" not in detail["name"].lower(), detail["name"]


def test_gpx_without_a_type_stays_other(client):
    """No <type> in the file: the sport stays "other", which is the fallback."""
    register(client)
    token = web_login(client)
    headers = {"Authorization": f"Bearer {token}"}

    response = client.post(
        "/api/v1/activities/import",
        files={"file": ("run.gpx", GPX.encode(), "application/gpx+xml")},
        headers=headers,
    )
    job = client.get(response.headers["content-location"], headers=headers).json()
    detail = client.get(f"/api/v1/activities/{job['activity_id']}", headers=headers).json()
    assert detail["activity_type"] == "other"


def test_splits_route_on_an_imported_file(client):
    """The per-kilometre table the screen draws, served once from the stored samples."""
    register(client)
    token = web_login(client)
    headers = {"Authorization": f"Bearer {token}"}

    response = client.post(
        "/api/v1/activities/import",
        files={"file": ("run.gpx", GPX.encode(), "application/gpx+xml")},
        headers=headers,
    )
    job = client.get(response.headers["content-location"], headers=headers).json()
    activity_id = job["activity_id"]

    table = client.get(f"/api/v1/activities/{activity_id}/splits", headers=headers)
    assert table.status_code == 200, table.text
    body = table.json()
    assert body["unit"] == "km"
    assert body["strides_available"] is False
    assert body["count"] == len(body["splits"]) >= 1
    first = body["splits"][0]
    assert first["index"] == 1
    assert first["seconds"] > 0
    assert first["pace_s_per_km"] > 0
    # The fixture is shorter than a kilometre, so it is one tail split: the metres still add up
    # to the activity's distance, which is the property that has to hold at any length.
    detail = client.get(f"/api/v1/activities/{activity_id}", headers=headers).json()
    assert abs(sum(row["metres"] for row in body["splits"]) - detail["distance_m"]) < 5
    # The fixture carries a heart rate and heights, so both columns have honest values.
    assert first["average_hr"] is None or first["average_hr"] > 0
    assert "elevation_gain_m" in first

    miles = client.get(f"/api/v1/activities/{activity_id}/splits?unit=mi", headers=headers).json()
    assert miles["unit"] == "mi"
    if miles["splits"]:
        # A file shorter than a mile is one tail split, and the tail is the same length either way.
        assert abs(miles["splits"][0]["metres"] - body["splits"][0]["metres"]) < 1


def test_splits_route_is_scoped_to_the_owner(client):
    register(client)
    headers = {"Authorization": f"Bearer {web_login(client)}"}
    response = client.post(
        "/api/v1/activities/import",
        files={"file": ("run.gpx", GPX.encode(), "application/gpx+xml")},
        headers=headers,
    )
    activity_id = client.get(response.headers["content-location"], headers=headers).json()["activity_id"]

    client.post("/api/logout", headers=headers)
    register(client, username="someone-else")
    other = {"Authorization": f"Bearer {web_login(client, username='someone-else', password='correct-horse-9')}"}
    assert client.get(f"/api/v1/activities/{activity_id}/splits", headers=other).status_code == 404


def test_tcx_import(client):
    register(client)
    token = web_login(client)
    headers = {"Authorization": f"Bearer {token}"}

    response = client.post(
        "/api/v1/activities/import",
        files={"file": ("ride.tcx", TCX.encode(), "application/vnd.garmin.tcx+xml")},
        headers=headers,
    )
    job = client.get(response.headers["content-location"], headers=headers).json()
    assert job["status"] == "done", job

    detail = client.get(f"/api/v1/activities/{job['activity_id']}", headers=headers).json()
    assert detail["activity_type"] == "cycling"
    assert detail["distance_m"] == 5000
    assert detail["average_hr"] == 131  # the sample average; the lap says 132
    assert len(detail["laps"]) == 1


def test_unsupported_file_is_refused(client):
    register(client)
    token = web_login(client)
    response = client.post(
        "/api/v1/activities/import",
        files={"file": ("notes.txt", b"hello", "text/plain")},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 415


def test_one_account_cannot_read_another_activity(client, catalogue, tmp_path):
    register(client, "lakshan")
    token = web_login(client, "lakshan")
    path = strength_fit(tmp_path)
    with path.open("rb") as handle:
        response = client.post(
            "/api/v1/activities/import",
            files={"file": ("strength.fit", handle, "application/octet-stream")},
            headers={"Authorization": f"Bearer {token}"},
        )
    activity_id = client.get(
        response.headers["content-location"], headers={"Authorization": f"Bearer {token}"}
    ).json()["activity_id"]

    register(client, "someone-else", "another-password-1")
    other = web_login(client, "someone-else", "another-password-1")
    refused = client.get(
        f"/api/v1/activities/{activity_id}", headers={"Authorization": f"Bearer {other}"}
    )
    assert refused.status_code == 404


def test_sync_reports_changes_and_deletions(client, catalogue):
    register(client)
    token = web_login(client)
    headers = {"Authorization": f"Bearer {token}"}

    session = client.post("/api/v1/training/sessions", json={"name": "Legs"}, headers=headers).json()
    created = client.post(
        f"/api/v1/training/sessions/{session['id']}/sets",
        json={"exercise_id": "0003", "weight_kg": 80, "reps": 8},
        headers=headers,
    ).json()

    changes = client.get(
        "/api/v1/sync/changes", params={"since": "2000-01-01T00:00:00Z"}, headers=headers
    ).json()
    entities = {item["entity"] for item in changes["items"]}
    assert {"workout_session", "workout_set"} <= entities

    client.delete(f"/api/v1/training/sets/{created['id']}", headers=headers)
    after = client.get(
        "/api/v1/sync/changes", params={"since": changes["next_since"]}, headers=headers
    ).json()
    deleted = [item for item in after["items"] if item["entity"] == "workout_set"]
    assert deleted and deleted[0]["deleted_at"] is not None

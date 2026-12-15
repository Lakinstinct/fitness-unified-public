"""One workout, two records: the link between an imported activity and a session.

openGym logs a workout; a watch file of the same workout arrives as an activity.
Until they are linked, the app counts the same session twice. These are the rules
that decide which session an activity may be linked to.
"""

from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone

from tests.conftest import register, web_login


def gpx_at(start: datetime) -> bytes:
    stamp = start.strftime("%Y-%m-%dT%H:%M:%SZ")
    later = (start + timedelta(minutes=40)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="test" xmlns="http://www.topografix.com/GPX/1/1">
 <trk><name>Session</name><type>strength_training</type><trkseg>
  <trkpt lat="12.9716" lon="77.5946"><time>{stamp}</time></trkpt>
  <trkpt lat="12.9816" lon="77.6046"><time>{later}</time></trkpt>
 </trkseg></trk>
</gpx>""".encode()


def setup(client):
    register(client)
    headers = {"Authorization": f"Bearer {web_login(client)}"}
    start = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(days=1)
    upload = client.post(
        "/api/v1/activities/import",
        headers={**headers, "Idempotency-Key": '"timeline-1"'},
        files={"file": ("session.gpx", io.BytesIO(gpx_at(start)), "application/gpx+xml")},
    )
    assert upload.status_code == 202, upload.text
    job = upload.json()["job_id"]
    activity_id = None
    for _ in range(20):
        status = client.get(f"/api/v1/activities/import/{job}", headers=headers).json()
        if status["status"] == "done":
            activity_id = status["activity_id"]
            break
        if status["status"] == "failed":
            break
    assert activity_id, status
    return headers, activity_id, start


def a_session(client, headers, start, name="Evening session"):
    answer = client.post(
        "/api/v1/training/sessions",
        headers=headers,
        json={"name": name, "started_at": start.isoformat()},
    )
    assert answer.status_code == 201, answer.text
    return answer.json()["id"]


def test_a_session_near_the_activity_is_offered_and_can_be_linked(client):
    headers, activity_id, start = setup(client)
    session_id = a_session(client, headers, start + timedelta(minutes=10))

    candidates = client.get(f"/api/v1/activities/{activity_id}/session-candidates", headers=headers).json()
    assert [c["id"] for c in candidates["items"]] == [session_id]

    linked = client.post(
        f"/api/v1/activities/{activity_id}/link-session",
        headers=headers,
        json={"session_id": session_id},
    )
    assert linked.status_code == 200, linked.text
    detail = client.get(f"/api/v1/activities/{activity_id}", headers=headers).json()
    assert detail["session_id"] == session_id

    # Linking is undoable: the two records stay, the claim goes.
    client.post(f"/api/v1/activities/{activity_id}/link-session", headers=headers, json={"session_id": None})
    assert client.get(f"/api/v1/activities/{activity_id}", headers=headers).json()["session_id"] is None


def test_a_session_far_away_is_not_offered(client):
    headers, activity_id, start = setup(client)
    a_session(client, headers, start + timedelta(hours=5))
    assert client.get(f"/api/v1/activities/{activity_id}/session-candidates", headers=headers).json()["items"] == []


def test_one_session_cannot_be_two_activities(client):
    headers, activity_id, start = setup(client)
    session_id = a_session(client, headers, start)
    assert client.post(
        f"/api/v1/activities/{activity_id}/link-session", headers=headers, json={"session_id": session_id}
    ).status_code == 200

    # A second activity of the same day cannot claim the same session.
    upload = client.post(
        "/api/v1/activities/import",
        headers={**headers, "Idempotency-Key": '"timeline-2"'},
        files={"file": ("other.gpx", io.BytesIO(gpx_at(start + timedelta(minutes=30))), "application/gpx+xml")},
    )
    job = upload.json()["job_id"]
    second = None
    for _ in range(20):
        status = client.get(f"/api/v1/activities/import/{job}", headers=headers).json()
        if status["status"] == "done":
            second = status["activity_id"]
            break
    assert second
    taken = client.post(
        f"/api/v1/activities/{second}/link-session", headers=headers, json={"session_id": session_id}
    )
    assert taken.status_code == 409
    # And it is not offered as a candidate either, because it is spoken for.
    assert client.get(f"/api/v1/activities/{second}/session-candidates", headers=headers).json()["items"] == []


def test_another_profiles_session_cannot_be_linked(client):
    headers, activity_id, start = setup(client)
    register(client, "sam")
    other_headers = {"Authorization": f"Bearer {web_login(client, 'sam')}"}
    foreign = a_session(client, other_headers, start)
    refused = client.post(
        f"/api/v1/activities/{activity_id}/link-session", headers=headers, json={"session_id": foreign}
    )
    assert refused.status_code == 404

"""The drawing endpoints: one activity's route, and every activity on one canvas."""

from __future__ import annotations

import io
import uuid

from sqlalchemy import delete

from tests.conftest import register, web_login

# Four fixes around Bengaluru, one every ~100 m, so the import has a real track.
A_GPX = b"""<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="test" xmlns="http://www.topografix.com/GPX/1/1">
 <trk><name>Morning run</name><type>running</type><trkseg>
  <trkpt lat="12.9716" lon="77.5946"><ele>920</ele><time>2026-12-01T10:00:00Z</time></trkpt>
  <trkpt lat="12.9726" lon="77.5956"><ele>921</ele><time>2026-12-01T10:01:00Z</time></trkpt>
  <trkpt lat="12.9736" lon="77.5966"><ele>922</ele><time>2026-12-01T10:02:00Z</time></trkpt>
  <trkpt lat="12.9746" lon="77.5976"><ele>923</ele><time>2026-12-01T10:03:00Z</time></trkpt>
 </trkseg></trk>
</gpx>"""


def sign_in(client) -> dict:
    register(client)
    token = web_login(client)
    return {"Authorization": f"Bearer {token}"}


def an_activity(client, headers: dict, key: str = "route-test-1") -> str:
    """Upload the GPX and wait for the import job, the way the app does."""

    upload = client.post(
        "/api/v1/activities/import",
        headers={**headers, "Idempotency-Key": f'"{key}"'},
        files={"file": ("run.gpx", io.BytesIO(A_GPX), "application/gpx+xml")},
    )
    assert upload.status_code == 202, upload.text
    job = upload.json()["job_id"]
    for _ in range(40):
        answer = client.get(f"/api/v1/activities/import/{job}", headers=headers).json()
        if answer["status"] == "done":
            assert answer.get("activity_id"), answer
            return answer["activity_id"]
        if answer["status"] == "failed":
            raise AssertionError(answer)
    raise AssertionError("the import did not finish")


def test_an_activity_draws_its_route(client):
    headers = sign_in(client)
    activity_id = an_activity(client, headers)

    drawn = client.get(f"/api/v1/visualisations/activities/{activity_id}/route.svg", headers=headers)

    assert drawn.status_code == 200, drawn.text
    assert drawn.headers["content-type"].startswith("image/svg+xml")
    assert drawn.headers["etag"].startswith('"')
    assert drawn.headers["cache-control"].startswith("private")
    assert drawn.headers["x-content-type-options"] == "nosniff"
    body = drawn.text
    assert body.startswith("<svg ")
    assert body.count("<path ") == 1
    assert 'aria-label="Route of Morning run"' in body
    assert "<script" not in body


def test_a_matching_etag_answers_304(client):
    headers = sign_in(client)
    activity_id = an_activity(client, headers)
    url = f"/api/v1/visualisations/activities/{activity_id}/route.svg"

    first = client.get(url, headers=headers)
    again = client.get(url, headers={**headers, "If-None-Match": first.headers["etag"]})

    assert again.status_code == 304
    assert again.content == b""
    assert again.headers["etag"] == first.headers["etag"]


def test_another_activity_is_not_found(client):
    headers = sign_in(client)
    missing = client.get(
        f"/api/v1/visualisations/activities/{uuid.uuid4()}/route.svg", headers=headers
    )
    assert missing.status_code == 404
    assert missing.json()["detail"]["type"] == "urn:fu:error:not-found"


def test_an_activity_without_positions_has_no_route(client):
    """A strength session, a treadmill run: the screen shows numbers and no drawing."""

    from app.core.db import get_engine
    from app.modules.activities.models import ActivityStream

    headers = sign_in(client)
    activity_id = an_activity(client, headers)
    with get_engine().begin() as connection:
        connection.execute(
            delete(ActivityStream).where(
                ActivityStream.activity_id == uuid.UUID(activity_id),
                ActivityStream.stream_type == "latlng",
            )
        )

    answer = client.get(
        f"/api/v1/visualisations/activities/{activity_id}/route.svg", headers=headers
    )
    assert answer.status_code == 404
    assert answer.json()["detail"]["type"] == "urn:fu:error:no-route"


def test_a_colour_that_is_not_a_colour_is_refused(client):
    headers = sign_in(client)
    activity_id = an_activity(client, headers)
    url = f"/api/v1/visualisations/activities/{activity_id}/route.svg"

    for attempt in ('#fff" onload="alert(1)', "red", "", "#12345g"):
        answer = client.get(url, headers=headers, params={"color": attempt})
        assert answer.status_code == 400, attempt
        assert answer.json()["detail"]["type"] == "urn:fu:error:invalid-color"

    good = client.get(url, headers=headers, params={"color": "#0a84ff"})
    assert good.status_code == 200
    assert 'stroke="#0a84ff"' in good.text


def test_every_activity_fits_on_one_canvas(client):
    headers = sign_in(client)
    an_activity(client, headers, key="map-test-1")

    drawn = client.get("/api/v1/visualisations/map.svg", headers=headers)

    assert drawn.status_code == 200, drawn.text
    assert drawn.headers["content-type"].startswith("image/svg+xml")
    assert drawn.text.count("<path ") == 1
    assert "stroke-opacity=" in drawn.text


def test_a_map_with_nothing_on_it_is_a_404(client):
    headers = sign_in(client)
    answer = client.get("/api/v1/visualisations/map.svg", headers=headers)
    assert answer.status_code == 404
    assert answer.json()["detail"]["type"] == "urn:fu:error:no-route"

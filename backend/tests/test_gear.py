"""Gear: shoes and bikes, and the distance counted against them."""

from __future__ import annotations

import io

from tests.conftest import register, web_login


def a_gpx() -> bytes:
    return b"""<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="test" xmlns="http://www.topografix.com/GPX/1/1">
 <trk><name>Evening run</name><type>running</type><trkseg>
  <trkpt lat="12.9716" lon="77.5946"><ele>920</ele><time>2026-12-01T10:00:00Z</time></trkpt>
  <trkpt lat="12.9816" lon="77.6046"><ele>922</ele><time>2026-12-01T10:10:00Z</time></trkpt>
  <trkpt lat="12.9916" lon="77.6146"><ele>925</ele><time>2026-12-01T10:20:00Z</time></trkpt>
 </trkseg></trk>
</gpx>"""


def sign_in(client) -> str:
    """Register, then sign in as the web client, which is where the token comes from."""

    register(client)
    return web_login(client)


def test_gear_is_added_listed_and_patched(client):
    token = sign_in(client)
    headers = {"Authorization": f"Bearer {token}"}
    made = client.post(
        "/api/v1/gear",
        headers=headers,
        json={"name": "Pegasus 41", "kind": "shoes", "brand": "Nike", "expected_distance_m": 800000},
    )
    assert made.status_code == 201, made.text
    gear = made.json()
    assert gear["total_distance_m"] == 0
    assert gear["wear"] == 0

    listed = client.get("/api/v1/gear", headers=headers).json()["items"]
    assert [g["name"] for g in listed] == ["Pegasus 41"]

    patched = client.patch(f"/api/v1/gear/{gear['id']}", headers=headers, json={"retired_on": "2026-12-01"})
    assert patched.json()["retired_on"] == "2026-12-01"


def test_an_activity_adds_its_distance_to_the_gear_it_was_done_with(client):
    token = sign_in(client)
    headers = {"Authorization": f"Bearer {token}"}
    gear = client.post(
        "/api/v1/gear", headers=headers, json={"name": "Bike", "kind": "bike", "expected_distance_m": 1000000}
    ).json()

    upload = client.post(
        "/api/v1/activities/import",
        headers={**headers, "Idempotency-Key": '"gear-test-1"'},
        files={"file": ("run.gpx", io.BytesIO(a_gpx()), "application/gpx+xml")},
    )
    assert upload.status_code == 202, upload.text
    job = upload.json()["job_id"]
    activity_id = None
    for _ in range(20):
        status = client.get(f"/api/v1/activities/import/{job}", headers=headers).json()
        if status["status"] == "done":
            activity_id = status.get("activity_id")
            break
        if status["status"] == "failed":
            break
    assert activity_id, status

    assigned = client.post(f"/api/v1/gear/{gear['id']}/assign", headers=headers, json={"activity_id": activity_id})
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["distance_m"] > 0
    assert assigned.json()["wear"] is not None

    # Removing the link takes the distance back off, because it is counted, not stored.
    client.delete(f"/api/v1/gear/{gear['id']}/assign/{activity_id}", headers=headers)
    assert client.get(f"/api/v1/gear/{gear['id']}", headers=headers).json()["distance_m"] == 0


def test_gear_belongs_to_one_profile(client):
    token = sign_in(client)
    headers = {"Authorization": f"Bearer {token}"}
    gear = client.post("/api/v1/gear", headers=headers, json={"name": "Shoes"}).json()

    register(client, "sam")
    other_headers = {"Authorization": f"Bearer {web_login(client, 'sam')}"}
    assert client.get(f"/api/v1/gear/{gear['id']}", headers=other_headers).status_code == 404
    assert client.get("/api/v1/gear", headers=other_headers).json()["items"] == []
    assert client.patch(f"/api/v1/gear/{gear['id']}", headers=other_headers, json={"name": "Mine"}).status_code == 404


def test_only_one_default_and_deleting_hides_it(client):
    token = sign_in(client)
    headers = {"Authorization": f"Bearer {token}"}
    first = client.post("/api/v1/gear", headers=headers, json={"name": "A", "is_default": True}).json()
    second = client.post("/api/v1/gear", headers=headers, json={"name": "B", "is_default": True}).json()
    items = {g["name"]: g for g in client.get("/api/v1/gear", headers=headers).json()["items"]}
    assert items["A"]["is_default"] is False
    assert items["B"]["is_default"] is True

    assert client.delete(f"/api/v1/gear/{second['id']}", headers=headers).status_code == 204
    assert [g["name"] for g in client.get("/api/v1/gear", headers=headers).json()["items"]] == ["A"]

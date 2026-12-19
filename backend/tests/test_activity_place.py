"""The place on an activity: looked up once at import, cached, never fatal.

The geocoder is never called for real here. Every test hands the module a stub
transport or a stubbed ``reverse``, so the suite needs no network and Nominatim's
rate limit does not slow it down.
"""

from __future__ import annotations

import io

import httpx
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.modules.activities import geocode
from app.modules.activities.models import GeocodePlace
from tests.conftest import register, web_login


class TestSettings:
    """What the geocoder reads, without touching the environment or the cache."""

    geocode_enabled = True
    geocode_user_agent = "strivue-test"
    geocode_min_interval_s = 0.0
    geocode_timeout_s = 1.0


@pytest.fixture()
def quiet_geocoder(monkeypatch):
    """No waiting between requests, and settings this test controls."""

    monkeypatch.setattr(geocode, "get_settings", lambda: TestSettings())
    monkeypatch.setattr(geocode, "_last_call", 0.0)
    yield


@pytest.fixture()
def cache_db():
    """A session over an in-memory database holding only the cache table."""

    engine = create_engine("sqlite://")
    GeocodePlace.__table__.create(engine)
    with Session(engine) as session:
        yield session


BENGALURU = {
    "display_name": "Shivajinagar, Bengaluru, Karnataka, India",
    "address": {"city": "Bengaluru", "state": "Karnataka", "country": "India"},
}


def answering(payload: dict, calls: list | None = None) -> httpx.MockTransport:
    """A transport that answers every request with one payload."""

    def handler(request: httpx.Request) -> httpx.Response:
        if calls is not None:
            calls.append(str(request.url))
        return httpx.Response(200, json=payload)

    return httpx.MockTransport(handler)


def failing(status: int = 503) -> httpx.MockTransport:
    return httpx.MockTransport(lambda request: httpx.Response(status))


def test_the_label_is_the_city_then_the_country():
    assert geocode.label_from(BENGALURU) == "Bengaluru, India"


def test_the_label_takes_whichever_settlement_key_nominatim_used():
    for key in ("city", "town", "village", "municipality", "hamlet", "county", "state"):
        payload = {"address": {key: "Somewhere", "country": "India"}}
        assert geocode.label_from(payload) == "Somewhere, India", key


def test_the_label_falls_back_to_the_first_part_of_the_display_name():
    payload = {"display_name": "Nandi Hills, Chikkaballapur, Karnataka, India", "address": {"country": "India"}}
    assert geocode.label_from(payload) == "Nandi Hills, India"


def test_the_label_is_empty_when_there_is_nothing_to_say():
    assert geocode.label_from({}) is None
    assert geocode.label_from({"address": {"country": "India"}}) is None


def test_the_same_start_point_is_looked_up_once(quiet_geocoder, cache_db):
    calls: list[str] = []
    transport = answering(BENGALURU, calls)

    first = geocode.place_for(cache_db, 12.9716, 77.5946, transport=transport)
    # 40 m up the road: the same cell, so no second request.
    second = geocode.place_for(cache_db, 12.9719, 77.5949, transport=transport)

    assert first == second == "Bengaluru, India"
    assert len(calls) == 1
    assert calls[0].startswith(geocode.NOMINATIM_URL)


def test_a_different_start_point_is_a_different_cell(quiet_geocoder, cache_db):
    calls: list[str] = []
    transport = answering(BENGALURU, calls)

    geocode.place_for(cache_db, 12.9716, 77.5946, transport=transport)
    geocode.place_for(cache_db, 12.9816, 77.6046, transport=transport)

    assert len(calls) == 2


def test_a_failed_lookup_is_not_cached_so_the_next_import_tries_again(quiet_geocoder, cache_db):
    assert geocode.place_for(cache_db, 12.9716, 77.5946, transport=failing()) is None
    assert cache_db.scalar(select(GeocodePlace)) is None


def test_an_empty_answer_is_an_answer_and_is_cached(quiet_geocoder, cache_db):
    calls: list[str] = []
    transport = answering({}, calls)

    assert geocode.place_for(cache_db, 0.5, -30.0, transport=transport) is None
    assert geocode.place_for(cache_db, 0.5, -30.0, transport=transport) is None

    row = cache_db.scalar(select(GeocodePlace))
    assert row is not None and row.place is None
    assert len(calls) == 1


def test_nothing_is_asked_when_the_geocoder_is_switched_off(quiet_geocoder, cache_db, monkeypatch):
    monkeypatch.setattr(geocode, "get_settings", lambda: type("S", (TestSettings,), {"geocode_enabled": False})())
    calls: list[str] = []

    assert geocode.place_for(cache_db, 12.9716, 77.5946, transport=answering(BENGALURU, calls)) is None
    assert calls == []


def test_the_first_position_skips_a_watch_that_never_fixed():
    pairs = [[0.0, 0.0], [0.0, 0.0], [12.9716, 77.5946], [12.98, 77.60]]
    assert geocode.first_position_of(pairs) == (12.9716, 77.5946)


def test_a_file_without_positions_has_no_first_position():
    assert geocode.first_position_of([]) is None
    assert geocode.first_position_of(None) is None


def a_gpx(lat: str = "12.9716", lon: str = "77.5946") -> bytes:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="test" xmlns="http://www.topografix.com/GPX/1/1">
 <trk><name>Morning run</name><type>running</type><trkseg>
  <trkpt lat="{lat}" lon="{lon}"><ele>920</ele><time>2026-12-01T10:00:00Z</time></trkpt>
  <trkpt lat="{lat}" lon="{lon}"><ele>922</ele><time>2026-12-01T10:10:00Z</time></trkpt>
 </trkseg></trk>
</gpx>""".encode()


def import_gpx(client, headers: dict, data: bytes, key: str) -> dict:
    """Upload one file and return the finished job."""

    upload = client.post(
        "/api/v1/activities/import",
        headers={**headers, "Idempotency-Key": f'"{key}"'},
        files={"file": ("run.gpx", io.BytesIO(data), "application/gpx+xml")},
    )
    assert upload.status_code == 202, upload.text
    return client.get(upload.headers["content-location"], headers=headers).json()


def sign_in(client) -> dict:
    register(client)
    return {"Authorization": f"Bearer {web_login(client)}"}


def test_an_import_stores_the_place_it_looked_up(client, quiet_geocoder, monkeypatch):
    monkeypatch.setattr(geocode, "reverse", lambda lat, lon, transport=None: "Bengaluru, India")
    headers = sign_in(client)

    job = import_gpx(client, headers, a_gpx(), "place-1")
    assert job["status"] == "done", job

    detail = client.get(f"/api/v1/activities/{job['activity_id']}", headers=headers).json()
    assert detail["place"] == "Bengaluru, India"

    listed = client.get("/api/v1/activities", headers=headers).json()["items"]
    assert listed[0]["place"] == "Bengaluru, India"


def test_an_import_survives_a_geocoder_that_cannot_answer(client, quiet_geocoder, monkeypatch):
    def down(lat, lon, transport=None):
        raise geocode.GeocodeUnavailable("HTTP 503")

    monkeypatch.setattr(geocode, "reverse", down)
    headers = sign_in(client)

    job = import_gpx(client, headers, a_gpx(), "place-2")
    assert job["status"] == "done", job

    detail = client.get(f"/api/v1/activities/{job['activity_id']}", headers=headers).json()
    assert detail["place"] is None
    assert detail["distance_m"] is not None


def test_a_file_with_no_real_position_gets_no_place_and_no_request(client, quiet_geocoder, monkeypatch):
    asked: list[tuple] = []
    monkeypatch.setattr(geocode, "reverse", lambda lat, lon, transport=None: asked.append((lat, lon)) or "Nowhere")
    headers = sign_in(client)

    job = import_gpx(client, headers, a_gpx("0.0", "0.0"), "place-3")
    assert job["status"] == "done", job

    detail = client.get(f"/api/v1/activities/{job['activity_id']}", headers=headers).json()
    assert detail["place"] is None
    assert asked == []


def test_two_imports_from_the_same_start_point_ask_once(client, quiet_geocoder, monkeypatch):
    asked: list[tuple] = []

    def answer(lat, lon, transport=None):
        asked.append((lat, lon))
        return "Bengaluru, India"

    monkeypatch.setattr(geocode, "reverse", answer)
    headers = sign_in(client)

    first = import_gpx(client, headers, a_gpx(), "place-4")
    second = import_gpx(client, headers, a_gpx("12.9717", "77.5947"), "place-5")
    assert first["status"] == second["status"] == "done"

    assert len(asked) == 1
    for job in (first, second):
        detail = client.get(f"/api/v1/activities/{job['activity_id']}", headers=headers).json()
        assert detail["place"] == "Bengaluru, India"

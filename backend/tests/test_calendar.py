"""The calendar feed: an address that answers without a session, and nothing else."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from tests.test_account import sign_up


def test_the_feed_is_off_until_it_is_switched_on(client):
    sign_up(client)
    assert client.get("/api/calendar").json() == {"on": False}


def test_switching_it_on_gives_an_address_that_answers(client):
    sign_up(client)
    made = client.post("/api/calendar", json={"done": True})
    assert made.status_code == 200
    view = made.json()
    assert view["on"] is True
    assert view["done"] is True
    assert "/api/calendar.ics?token=" in view["url"]

    token = view["url"].split("token=")[-1]
    # No cookie on this request: the token is the credential.
    client.cookies.clear()
    feed = client.get(f"/api/calendar.ics?token={token}")
    assert feed.status_code == 200
    assert feed.headers["content-type"].startswith("text/calendar")
    body = feed.text
    assert body.startswith("BEGIN:VCALENDAR\r\n")
    assert "VERSION:2.0" in body
    assert body.rstrip().endswith("END:VCALENDAR")
    assert "PRODID:-//Fitness Unified//Plan//EN" in body


def test_a_plan_day_becomes_a_weekly_event(client, catalogue):
    sign_up(client)
    routine = client.post(
        "/api/v1/training/routines",
        json={"name": "Push Pull Legs", "schedule": "weekday", "days": [{"name": "Push", "weekday": 0}]},
    )
    assert routine.status_code in (200, 201), routine.text

    token = client.post("/api/calendar", json={"done": False}).json()["url"].split("token=")[-1]
    client.cookies.clear()
    body = client.get(f"/api/calendar.ics?token={token}").text
    assert "BEGIN:VEVENT" in body
    assert "SUMMARY:Push Pull Legs: Push" in body
    assert "RRULE:FREQ=WEEKLY;BYDAY=MO" in body


def test_a_finished_session_appears_only_when_asked(client, catalogue):
    sign_up(client)
    routine = client.post(
        "/api/v1/training/routines",
        json={"name": "Base", "schedule": "weekday", "days": [{"name": "Day A", "weekday": 2}]},
    ).json()
    day_id = routine["days"][0]["id"] if routine.get("days") else None
    started = datetime.now(timezone.utc) - timedelta(days=1)
    session = client.post(
        "/api/v1/training/sessions",
        json={"routine_day_id": day_id, "name": "Evening session", "started_at": started.isoformat()},
    )
    assert session.status_code in (200, 201), session.text

    off = client.post("/api/calendar", json={"done": False}).json()["url"].split("token=")[-1]
    client.cookies.clear()
    assert "Evening session" not in client.get(f"/api/calendar.ics?token={off}").text

    sign_up_again = client.post("/api/login/password", json={"name": "lakshan", "password": "correct-horse-9"})
    assert sign_up_again.status_code == 200
    on = client.post("/api/calendar", json={"done": True}).json()["url"].split("token=")[-1]
    client.cookies.clear()
    assert "Evening session" in client.get(f"/api/calendar.ics?token={on}").text


def test_renewing_retires_the_old_address(client):
    sign_up(client)
    first = client.post("/api/calendar", json={"done": False}).json()["url"].split("token=")[-1]
    second = client.post("/api/calendar", json={"renew": True}).json()["url"].split("token=")[-1]
    assert first != second
    client.cookies.clear()
    assert client.get(f"/api/calendar.ics?token={first}").status_code == 404
    assert client.get(f"/api/calendar.ics?token={second}").status_code == 200


def test_turning_it_off_stops_the_address(client):
    sign_up(client)
    token = client.post("/api/calendar", json={"done": False}).json()["url"].split("token=")[-1]
    assert client.delete("/api/calendar").json() == {"ok": True, "on": False}
    client.cookies.clear()
    assert client.get(f"/api/calendar.ics?token={token}").status_code == 404


def test_the_feed_needs_a_session_to_be_changed(client):
    client.cookies.clear()
    assert client.get("/api/calendar").status_code == 401
    assert client.post("/api/calendar", json={}).status_code == 401


def test_the_switch_off_answers_a_post_as_well_as_a_delete(client):
    """Settings → Integrations turns the feed off with a POST, which used to be a 404."""

    sign_up(client)
    assert client.post("/api/calendar", json={"done": True}).json()["on"] is True
    off = client.post("/api/calendar/revoke", json={})
    assert off.status_code == 200
    assert off.json() == {"ok": True, "on": False}
    assert client.get("/api/calendar").json() == {"on": False}

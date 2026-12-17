"""Web Push: this server's own keys, and subscriptions that stay their owner's."""

from __future__ import annotations

import base64

from tests.test_account import sign_up

SUB = {
    "endpoint": "https://push.example.com/send/abc123",
    "keys": {
        "p256dh": "BNcRdreALRFXTkOOUHK1EtK2wtaz5Ry4YfYCA_0QTpQtUbVlUls0VJXg7A8u-Ts1XbjhazAkj7I99e8QcYP7DkM",
        "auth": "tBHItJI5svbpez7KI4CCXg",
    },
}


def test_the_public_key_is_a_vapid_key_and_stays_the_same(client):
    first = client.get("/api/push/public-key").json()["key"]
    second = client.get("/api/push/public-key").json()["key"]
    assert first == second
    raw = base64.urlsafe_b64decode(first + "=" * (-len(first) % 4))
    # An uncompressed P-256 point: 0x04 and 64 bytes.
    assert len(raw) == 65 and raw[0] == 0x04


def test_a_subscription_is_stored_once_and_can_be_removed(client):
    sign_up(client)
    first = client.post("/api/push/subscribe", json={"subscription": SUB})
    assert first.status_code == 200, first.text
    assert first.json()["devices"] == 1

    # Sending it again is an upsert, not a second device.
    again = client.post("/api/push/subscribe", json={"subscription": SUB})
    assert again.json()["devices"] == 1

    gone = client.post("/api/push/unsubscribe", json={"endpoint": SUB["endpoint"]})
    assert gone.json()["devices"] == 0


def test_a_subscription_that_is_not_one_is_refused(client):
    sign_up(client)
    assert client.post("/api/push/subscribe", json={"subscription": {}}).status_code == 400
    assert (
        client.post(
            "/api/push/subscribe",
            json={"subscription": {"endpoint": "http://insecure.example/x", "keys": SUB["keys"]}},
        ).status_code
        == 400
    )
    bad_keys = {"endpoint": SUB["endpoint"], "keys": {"p256dh": "x", "auth": "y"}}
    assert client.post("/api/push/subscribe", json={"subscription": bad_keys}).status_code == 400


def test_another_profile_cannot_take_over_an_endpoint(client):
    sign_up(client)
    assert client.post("/api/push/subscribe", json={"subscription": SUB}).status_code == 200
    client.post("/api/logout")
    sign_up(client, "sam")
    taken = client.post("/api/push/subscribe", json={"subscription": SUB})
    assert taken.status_code == 409
    assert taken.json()["code"] == "owned"


def test_a_test_push_reaches_every_device_and_drops_the_dead_ones(client, monkeypatch):
    from pywebpush import WebPushException

    from app.modules.opengym_compat import push as push_module

    sign_up(client)
    live = dict(SUB)
    dead = {
        "endpoint": "https://push.example.com/send/dead",
        "keys": SUB["keys"],
    }
    client.post("/api/push/subscribe", json={"subscription": live})
    client.post("/api/push/subscribe", json={"subscription": dead})

    calls = []

    class FakeResponse:
        status_code = 410

    def fake_webpush(**kwargs):
        calls.append(kwargs["subscription_info"]["endpoint"])
        if kwargs["subscription_info"]["endpoint"].endswith("dead"):
            raise WebPushException("gone", response=FakeResponse())
        return None

    monkeypatch.setattr("pywebpush.webpush", fake_webpush)
    answer = client.post("/api/push/test")
    assert answer.status_code == 200
    body = answer.json()
    assert body["sent"] == 1
    assert body["removed"] == 1
    assert body["devices"] == 1
    assert len(calls) == 2
    # The dead one is gone, so the next test send has one device to reach.
    again = client.post("/api/push/test")
    assert again.json()["sent"] == 1


def test_push_routes_need_a_session(client):
    client.cookies.clear()
    assert client.post("/api/push/subscribe", json={"subscription": SUB}).status_code == 401
    assert client.post("/api/push/unsubscribe", json={"endpoint": SUB["endpoint"]}).status_code == 401
    assert client.post("/api/push/test").status_code == 401


def test_status_says_whether_this_endpoint_is_subscribed_and_which_device(client):
    """openGym's client asks before it subscribes again: it needs both answers to file the row."""

    sign_up(client)
    empty = client.get("/api/push/status", params={"endpoint": SUB["endpoint"]}).json()
    assert empty["subscribed"] is False
    assert empty["deviceId"] is None

    assert client.post("/api/push/subscribe", json={"subscription": SUB, "deviceId": "dev-1"}).status_code == 200
    now = client.get("/api/push/status", params={"endpoint": SUB["endpoint"]}).json()
    assert now == {"subscribed": True, "deviceId": "dev-1", "devices": 1}


def test_the_rest_timer_is_booked_cancelled_and_bounded(client):
    """Settings → Workout books the end of a rest so a suspended tab still announces it."""

    sign_up(client)
    assert client.post("/api/push/rest-timer", json={"seconds": 0}).status_code == 400
    assert client.post("/api/push/rest-timer", json={"seconds": 99999}).status_code == 400
    booked = client.post("/api/push/rest-timer", json={"seconds": 90, "deviceId": "dev-1", "next": "Bench press, 80 kg × 8"})
    assert booked.status_code == 200, booked.text
    assert booked.json() == {"ok": True, "seconds": 90, "device": "dev-1"}
    # A second booking on the same device replaces the first rather than stacking.
    again = client.post("/api/push/rest-timer", json={"seconds": 60, "deviceId": "dev-1"})
    assert again.status_code == 200
    dropped = client.post("/api/push/rest-timer/cancel", json={"deviceId": "dev-1"})
    assert dropped.json() == {"ok": True, "cancelled": True}
    nothing = client.post("/api/push/rest-timer/cancel", json={"deviceId": "dev-1"})
    assert nothing.json() == {"ok": True, "cancelled": False}

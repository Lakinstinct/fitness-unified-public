"""The media store: bytes in, the same bytes out, and nothing else accepted."""

from __future__ import annotations

import hashlib

from tests.test_account import sign_up

# A real 1x1 PNG, so the magic bytes are what a phone would send.
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
    "890000000a49444154789c6360000002000154a24f6d0000000049454e44ae426082"
)
DIGEST = hashlib.sha256(PNG).hexdigest()


def test_a_picture_goes_in_and_comes_back(client):
    sign_up(client)
    put = client.put(f"/api/media/{DIGEST}", content=PNG, headers={"Content-Type": "image/png"})
    assert put.status_code == 200, put.text
    assert put.json()["mime"] == "image/png"
    assert put.json()["size"] == len(PNG)

    got = client.get(f"/api/media/{DIGEST}")
    assert got.status_code == 200
    assert got.content == PNG
    assert got.headers["etag"] == f'"{DIGEST}"'


def test_bytes_that_do_not_match_their_name_are_refused(client):
    sign_up(client)
    lied = hashlib.sha256(b"something else").hexdigest()
    put = client.put(f"/api/media/{lied}", content=PNG)
    assert put.status_code == 400
    assert put.json()["code"] == "hash-mismatch"


def test_a_file_that_is_not_a_picture_video_or_sound_is_refused(client):
    sign_up(client)
    zip_bytes = b"PK\x03\x04" + b"\x00" * 40
    digest = hashlib.sha256(zip_bytes).hexdigest()
    put = client.put(f"/api/media/{digest}", content=zip_bytes)
    assert put.status_code == 415
    assert put.json()["code"] == "bad-type"


def test_the_name_must_be_a_sha256(client):
    sign_up(client)
    assert client.put("/api/media/not-a-hash", content=PNG).status_code == 400


def test_a_file_is_only_ever_the_owners(client):
    sign_up(client)
    assert client.put(f"/api/media/{DIGEST}", content=PNG).status_code == 200
    client.post("/api/logout")
    sign_up(client, "sam")
    assert client.get(f"/api/media/{DIGEST}").status_code == 404
    assert client.post("/api/media/missing", json={"hashes": [DIGEST]}).json() == {"missing": [DIGEST]}


def test_missing_answers_only_what_is_not_there(client):
    sign_up(client)
    client.put(f"/api/media/{DIGEST}", content=PNG)
    other = hashlib.sha256(b"x" * 32).hexdigest()
    answer = client.post("/api/media/missing", json={"hashes": [DIGEST, other]}).json()
    assert answer == {"missing": [other]}
    assert client.post("/api/media/missing", json={"hashes": ["nope"]}).status_code == 400


def test_a_sweep_removes_only_what_the_document_does_not_name(client):
    sign_up(client)
    client.put(f"/api/media/{DIGEST}", content=PNG)
    # An empty document removes nothing: a wrong sweep would delete every picture.
    kept = client.post("/api/media/sweep").json()
    assert kept["removed"] == 0
    assert kept.get("skipped") is True

    # A document that references it keeps it.
    client.put("/api/data", json={"state": {"exMedia": {"0001": {"hash": DIGEST}}}})
    assert client.post("/api/media/sweep").json()["removed"] == 0

    # A document that does not reference it removes it.
    client.put("/api/data", json={"state": {"exMedia": {}}})
    swept = client.post("/api/media/sweep").json()
    assert swept["removed"] == 1
    assert swept["freedBytes"] == len(PNG)
    assert client.get(f"/api/media/{DIGEST}").status_code == 404


def test_an_upload_needs_a_session(client):
    client.cookies.clear()
    assert client.put(f"/api/media/{DIGEST}", content=PNG).status_code == 401
    assert client.get(f"/api/media/{DIGEST}").status_code == 401
    assert client.post("/api/media/missing", json={"hashes": []}).status_code == 401

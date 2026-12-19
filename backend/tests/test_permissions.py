"""The permission disclosure: the endpoint, and that it still describes this build.

The JSON is generated from the Android manifest (``mobile/permissions/disclosure.py``), so these
tests hold the two things a generator can still get wrong: the file it serves being the file the
repository committed, and every permission in it having something a person can understand.
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.permissions.routes import router

REPO = Path(__file__).resolve().parents[2]
SERVED = REPO / "backend" / "app" / "modules" / "permissions" / "permissions.json"
MERGED = REPO / "mobile" / "permissions" / "merged-manifest.json"
CATALOG = REPO / "mobile" / "permissions" / "catalog.json"


def client() -> TestClient:
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    return TestClient(app)


def test_endpoint_serves_the_generated_file() -> None:
    r = client().get("/api/v1/permissions")
    assert r.status_code == 200
    assert r.json() == json.loads(SERVED.read_text(encoding="utf-8"))


def test_counts_add_up() -> None:
    body = client().get("/api/v1/permissions").json()
    counts = body["counts"]
    assert counts["total"] == len(body["permissions"])
    assert counts["asked"] + counts["internal"] == counts["total"]
    assert counts["required"] + counts["optional"] == counts["asked"]
    listed = sum(len(g["items"]) for g in body["groups"])
    assert listed == counts["total"], "a permission is missing from the grouped view"


def test_every_permission_is_explained_without_jargon() -> None:
    body = client().get("/api/v1/permissions").json()
    for p in body["permissions"]:
        assert p["short"].strip(), p["id"]
        assert len(p["why"].split()) >= 6, f"{p['id']} needs a real sentence, not a label"
        assert p["need"] in ("required", "optional"), p["id"]
        assert p["audience"] in ("you", "internal"), p["id"]
        assert p["if_refused"].strip(), p["id"]


def test_matches_the_committed_manifest_and_catalog() -> None:
    merged = json.loads(MERGED.read_text(encoding="utf-8"))
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))["permissions"]
    declared = {p["name"] for p in merged["permissions"]}
    assert declared == set(catalog), "catalog.json and the merged manifest disagree"
    served = {p["id"] for p in json.loads(SERVED.read_text(encoding="utf-8"))["permissions"]}
    assert served == declared, "run mobile/permissions/disclosure.py generate"

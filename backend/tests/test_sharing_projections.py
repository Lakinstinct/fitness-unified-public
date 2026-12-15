"""The projection says what openGym's own projection says.

``tests/fixtures/projection-parity.json`` is generated from upstream's
``api/trainers/projections.js`` by ``scripts/sharing/projection-parity.mjs``, over
one member document and six sets of granted levels. This is the test that makes the
port safe to put in front of a member's data: the same document, the same levels,
the same answer.

Three things are left out on purpose, and they are named here rather than quietly
skipped:

- ``metrics`` inside the detail, and ``streak``, ``week`` and ``flags`` inside the
  summary. The streak is openGym's freeze-rule walk (``api/coach/core/streak.js``)
  and the week's planned count comes from its planner (``api/queue.js``: queue,
  pins and the combined pick). Neither module is ported yet, so this build's streak
  is weeks in a row with a session and its planned count is days the plan names
  something for. Both are honest, neither is upstream's number, and
  ``docs/SHARING.md`` says so.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.modules.sharing.projections import project, summarize

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "projection-parity.json").read_text())

PROFILE = {
    "unit": "kg",
    "weekStart": "mon",
    "workouts": [
        {
            "d": "2026-12-15",
            "start": 1000,
            "end": 3601000,
            "name": "Squat day",
            "entries": [
                {"id": "0003", "sets": [{"w": 100, "r": 5, "done": True}, {"w": 60, "r": 8, "warmup": True, "done": True}]}
            ],
            "prs": ["0003"],
        },
        {
            "d": "2026-12-13",
            "start": 1000,
            "end": 2401000,
            "name": "Bench day",
            "entries": [{"id": "0001", "sets": [{"w": 80, "r": 5, "done": True}], "note": "slow"}],
            "note": "felt heavy",
        },
        {
            "d": "2026-12-08",
            "start": 1000,
            "end": 3001000,
            "name": "Pull day",
            "entries": [{"id": "0004", "sets": [{"w": 0, "r": 8, "done": True}]}],
        },
        {
            "d": "2026-11-30",
            "start": 1000,
            "end": 2400000,
            "name": "Legs",
            "entries": [{"id": "0003", "sets": [{"w": 110, "r": 3, "done": True}]}],
        },
    ],
    "bodyweight": [{"d": "2026-11-20", "w": 80}, {"d": "2026-12-14", "w": 78.5}],
    "measurements": [{"d": "2026-12-01", "chest": 102, "note": "morning"}],
    "customMeasurements": [{"id": "m1", "name": "Waist", "unit": "cm"}],
    "dayNotes": {"2026-12-14": {"tag": "sleep", "text": "slept badly"}},
    "routines": [{"id": "r1", "name": "Full body", "ex": [{"id": "0003", "sets": 3}], "photo": "x"}],
    "customEx": [{"id": "0003", "name": "Back Squat", "muscles": ["quads"]}],
    "dayPlan": {"2026-12-17": "r1", "2026-10-01": "r1"},
    "targetW": 75,
}

SUMMARY_KEYS = ("lastWorkout", "perWeek", "idleDays", "weight", "unit", "shares")


def test_the_summary_matches_upstream():
    for case in FIXTURE["cases"]:
        mine = summarize(PROFILE, case["levels"], today=FIXTURE["today"])
        for key in SUMMARY_KEYS:
            assert mine.get(key) == case["summary"].get(key), (key, case["levels"])


def test_the_detail_matches_upstream_category_for_category():
    for case in FIXTURE["cases"]:
        mine = project(PROFILE, case["levels"], today=FIXTURE["today"], limit=2)
        theirs = case["project"]
        assert set(mine) == set(theirs), case["levels"]
        for key in theirs:
            if key == "metrics":
                continue
            assert mine[key] == theirs[key], (key, case["levels"])


def test_a_category_at_off_is_absent_not_empty():
    for case in FIXTURE["cases"]:
        mine = project(PROFILE, case["levels"], today=FIXTURE["today"])
        for category in ("metrics", "workouts", "plans", "bodyweight", "measurements", "notes", "photos", "nutrition"):
            if case["levels"].get(category, "off") == "off":
                assert category not in mine, (category, case["levels"])


def test_a_document_that_does_not_exist_shares_nothing():
    empty = FIXTURE["empty"]
    assert summarize(None, empty["summary"] and FIXTURE["cases"][0]["levels"], today=FIXTURE["today"])["shares"] == empty["summary"]["shares"]
    mine = project(None, FIXTURE["cases"][0]["levels"], today=FIXTURE["today"])
    assert set(mine) == set(empty["project"])

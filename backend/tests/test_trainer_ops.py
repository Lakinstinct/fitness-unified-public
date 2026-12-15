"""A trainer's writes: what gets through, what it does to the member's document, and the undo."""

from __future__ import annotations

import copy

import pytest

from app.modules.sharing.ops import (
    OpError,
    apply_ops,
    apply_restores,
    clean_ops,
    fingerprint_of,
    routine_copy,
)

BY = {"id": "t1", "name": "marco"}
T = 1_700_000_000_000


def fresh() -> dict:
    return {
        "unit": "kg",
        "routines": [{"id": "r1", "name": "Full body", "ex": [{"id": "0003", "sets": 3}], "_ts": 1}],
        "week": {"1": ["r1"]},
        "workouts": [
            {
                "d": "2026-12-15",
                "start": 1_000,
                "end": 3_601_000,
                "name": "Squat day",
                "entries": [{"id": "0003", "sets": [{"w": 100, "r": 5, "done": True}]}],
                "_ts": 5,
            }
        ],
        "bodyweight": [{"d": "2026-11-20", "w": 80, "t": 7}, {"d": "2026-12-14", "w": 78.5, "t": 8}],
        "measurements": [{"d": "2026-12-01", "chest": 102, "t": 9}],
    }


ROUTINE = {"name": "Upper A", "ex": [{"id": "0001", "sets": 4, "target": {"r": 8}}]}


# ---------------------------------------------------------------- what gets through


def test_unknown_ops_and_the_server_s_own_are_refused():
    for raw in (
        [{"op": "profile.wipe"}],
        [{"op": "custom.put", "exercise": {"id": "x", "name": "x"}}],
        [{"op": "week.add", "day": 1}],
        [],
        "not a list",
    ):
        with pytest.raises(OpError) as caught:
            clean_ops(raw)
        assert caught.value.status == 400


def test_a_routine_is_checked_before_it_is_written():
    with pytest.raises(OpError):
        clean_ops([{"op": "routine.put", "routine": {"name": "", "ex": []}}])
    with pytest.raises(OpError):
        clean_ops([{"op": "routine.put", "routine": {"name": "x", "ex": [{"sets": 3}]}}])
    # Media never travels to another profile.
    cleaned = clean_ops([{"op": "routine.put", "routine": {"name": "x", "ex": [{"id": "0001", "photo": {"hash": "a" * 64}}], "photo": "x"}}])
    assert "photo" not in cleaned[0]["routine"]
    assert "photo" not in cleaned[0]["routine"]["ex"][0]


def test_a_set_change_has_to_change_something():
    with pytest.raises(OpError):
        clean_ops([{"op": "workout.edit", "id": "w1", "sets": [{"e": 0, "s": 0, "ex": "0003"}]}])


def test_more_than_twenty_ops_at_once_is_refused():
    with pytest.raises(OpError):
        clean_ops([{"op": "week.set", "day": 0, "ids": []}] * 21)


# ---------------------------------------------------------------- a routine, and its undo


def test_a_routine_arrives_stamped_and_labelled_and_undo_takes_it_away():
    state = fresh()
    records = apply_ops(state, clean_ops([{"op": "routine.put", "routine": ROUTINE}]), by=BY, t=T)
    assert len(records) == 1
    record = records[0]
    assert record["cat"] == "plans"
    assert record["summary"]["isNew"] is True
    added = next(r for r in state["routines"] if r["id"].startswith("tr_"))
    assert added["name"] == "Upper A"
    assert added["_ts"] == T
    assert added["_by"] == {"kind": "trainer", "id": "t1", "name": "marco", "at": T}
    # The member's own routine is untouched.
    assert next(r for r in state["routines"] if r["id"] == "r1")["_ts"] == 1

    apply_restores(state, record["inverse"], t=T + 1)
    assert [r["id"] for r in state["routines"]] == ["r1"]
    # The deletion is recorded with the entry's own time, so an older copy does not come back.
    assert state["deleted"]["routines"][added["id"]] == T


def test_a_second_version_stamps_only_what_changed():
    state = fresh()
    clean = clean_ops([{"op": "routine.put", "routine": ROUTINE}])
    first = apply_ops(state, clean, by=BY, t=T)
    routine_id = first[0]["summary"]["id"]
    later = T + 1000
    version = routine_copy({"id": routine_id, **ROUTINE, "name": "Upper A (v2)"})
    second = apply_ops(state, clean_ops([{"op": "routine.put", "id": routine_id, "routine": version}]), by=BY, t=later)
    assert second[0]["summary"]["isNew"] is False
    entry = next(r for r in state["routines"] if r["id"] == routine_id)
    assert entry["name"] == "Upper A (v2)"
    assert entry["_ts"] == later
    # Only the name moved, so only the name carries the new per-field stamp.
    assert entry["_f"]["name"] == later
    assert "_f" not in entry or entry["_f"].get("ex", 0) <= T


def test_removing_a_routine_takes_it_off_the_week_plan_and_undo_puts_both_back():
    state = fresh()
    records = apply_ops(state, clean_ops([{"op": "routine.remove", "id": "r1"}]), by=BY, t=T)
    assert state["routines"] == []
    assert state["week"] == {}
    assert state["edited"]["week.1"] == T
    apply_restores(state, records[0]["inverse"], t=T + 1)
    assert [r["id"] for r in state["routines"]] == ["r1"]
    assert state["week"]["1"] == ["r1"]


def test_a_weekday_can_be_set_and_emptied():
    state = fresh()
    records = apply_ops(state, clean_ops([{"op": "week.set", "day": 3, "ids": ["r1"]}]), by=BY, t=T)
    assert state["week"]["3"] == ["r1"]
    assert records[0]["summary"]["name"] == "Full body"
    apply_ops(state, clean_ops([{"op": "week.set", "day": 3, "ids": []}]), by=BY, t=T + 1)
    assert "3" not in state["week"]
    apply_restores(state, records[0]["inverse"], t=T + 2)
    assert "3" not in state["week"]  # it was not there before either


def test_a_weekday_naming_a_routine_that_is_not_there_is_refused():
    state = fresh()
    with pytest.raises(OpError) as caught:
        apply_ops(state, clean_ops([{"op": "week.set", "day": 3, "ids": ["nope"]}]), by=BY, t=T)
    assert caught.value.status == 404


# ---------------------------------------------------------------- weights, check-ins, workouts


def test_a_weigh_in_is_stamped_with_t_and_kept_in_date_order():
    state = fresh()
    apply_ops(state, clean_ops([{"op": "bodyweight.put", "d": "2026-12-10", "w": 79.25}]), by=BY, t=T)
    days = [row["d"] for row in state["bodyweight"]]
    assert days == ["2026-11-20", "2026-12-10", "2026-12-14"]
    row = next(r for r in state["bodyweight"] if r["d"] == "2026-12-10")
    assert row["t"] == T
    assert row["w"] == 79.25
    assert row["_by"]["kind"] == "trainer"


def test_a_check_in_takes_known_measurements_only():
    with pytest.raises(OpError):
        clean_ops([{"op": "measurement.put", "d": "2026-12-14", "values": {"wingspan": 180}}])
    state = fresh()
    apply_ops(state, clean_ops([{"op": "measurement.put", "d": "2026-12-14", "values": {"waist": 84.5}}]), by=BY, t=T)
    row = next(r for r in state["measurements"] if r["d"] == "2026-12-14")
    assert row["waist"] == 84.5
    assert row["t"] == T


def test_a_set_correction_lands_on_the_set_the_projection_showed():
    state = fresh()
    apply_ops(
        state,
        clean_ops([{"op": "workout.edit", "id": "2026-12-15|1000", "sets": [{"e": 0, "s": 0, "ex": "0003", "w": 102.5, "r": 6}]}]),
        by=BY,
        t=T,
    )
    set_one = state["workouts"][0]["entries"][0]["sets"][0]
    assert (set_one["w"], set_one["r"]) == (102.5, 6)
    assert state["workouts"][0]["_edit"] == {"kind": "trainer", "id": "t1", "name": "marco", "at": T}


def test_a_set_correction_against_a_workout_that_moved_on_is_refused():
    state = fresh()
    with pytest.raises(OpError) as caught:
        apply_ops(state, clean_ops([{"op": "workout.edit", "id": "2026-12-15|1000", "sets": [{"e": 0, "s": 0, "ex": "9999", "w": 1}]}]), by=BY, t=T)
    assert caught.value.status == 409
    assert caught.value.code == "changed-since"


def test_a_new_workout_gets_an_id_of_its_own():
    state = fresh()
    workout = {"d": "2026-12-16", "name": "Legs", "entries": [{"id": "0003", "sets": [{"w": 100, "r": 5}]}]}
    records = apply_ops(state, clean_ops([{"op": "workout.add", "workout": workout}]), by=BY, t=T)
    added = records[0]["summary"]
    assert added["name"] == "Legs"
    new_id = records[0]["inverse"][0]["key"]
    entry = next(w for w in state["workouts"] if w.get("id") == new_id)
    assert entry["id"].startswith("tw_")
    assert entry["_by"]["kind"] == "trainer"


# ---------------------------------------------------------------- "changed since"


def test_the_fingerprint_moves_when_the_member_edits_the_entry_afterwards():
    state = fresh()
    records = apply_ops(state, clean_ops([{"op": "bodyweight.put", "d": "2026-12-14", "w": 78}]), by=BY, t=T)
    before = fingerprint_of(state, records[0]["touched"])
    # The member's own edit of the same day, later.
    row = next(r for r in state["bodyweight"] if r["d"] == "2026-12-14")
    row["w"] = 77.4
    row["t"] = T + 5000
    after = fingerprint_of(state, records[0]["touched"])
    assert before != after
    # Stamps and labels alone do not move it.
    state2 = copy.deepcopy(state)
    next(r for r in state2["bodyweight"] if r["d"] == "2026-12-14")["t"] = T + 9000
    assert fingerprint_of(state2, records[0]["touched"]) == after

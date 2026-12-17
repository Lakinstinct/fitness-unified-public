"""The split rule, on streams whose answer is known by construction."""

from __future__ import annotations

from app.modules.activities.splits import splits, summary, to_payload


def straight(metres: float, seconds: float, step_m: float = 100.0):
    """A flat straight run: one sample every `step_m` metres, constant speed."""

    count = int(metres // step_m)
    distance = [i * step_m for i in range(count + 1)]
    time = [1_000 + i * (seconds / count) for i in range(count + 1)]
    return distance, time


def test_even_pace_gives_equal_splits():
    distance, time = straight(3_000, 900)  # 3 km in 15:00, so 5:00 per km
    rows = splits(distance=distance, time=time)
    assert len(rows) == 3
    assert [row.label for row in rows] == ["1", "2", "3"]
    assert all(abs(row.pace_s_per_km - 300) < 6 for row in rows)
    assert all(row.metres == 1000 for row in rows)


def test_a_fast_kilometre_is_named_as_the_fastest():
    # 1 km in 4:00, 1 km in 6:00, 1 km in 5:00.
    distance = [0, 500, 1000, 1500, 2000, 2500, 3000]
    time = [0, 120, 240, 420, 600, 750, 900]
    rows = splits(distance=distance, time=time)
    assert len(rows) == 3
    assert rows[0].pace_s_per_km == 240
    assert rows[1].pace_s_per_km == 360
    assert summary(rows)["fastest_index"] == 1
    assert summary(rows)["slowest_index"] == 2


def test_the_tail_is_kept_only_when_it_is_worth_reading():
    distance, time = straight(7_300, 2_190)
    rows = splits(distance=distance, time=time)
    assert [row.label for row in rows] == ["1", "2", "3", "4", "5", "6", "7", "+"]
    assert rows[-1].metres == 300

    distance, time = straight(7_050, 2_115)
    rows = splits(distance=distance, time=time)
    assert [row.label for row in rows] == ["1", "2", "3", "4", "5", "6", "7"]


def test_climb_and_heart_rate_are_per_split():
    # Two kilometres, 100 m steps: the first climbs 50 m, the second drops 50 m.
    distance = [i * 100 for i in range(21)]
    time = [i * 30 for i in range(21)]
    altitude = [100 + i * 5 for i in range(11)] + [150 - i * 5 for i in range(10)]
    heart_rate = [120] * 11 + [150] * 10
    rows = splits(distance=distance, time=time, altitude=altitude, heart_rate=heart_rate)
    assert len(rows) == 2
    assert rows[0].elevation_gain_m == 50.0
    assert rows[0].elevation_loss_m == 0.0
    assert rows[0].average_hr == 120
    # The first sample of the second split is the 150 m summit itself, so the drop across the
    # split is 45 m: 150 down to 105, which is what the file holds.
    assert rows[1].elevation_loss_m == 45.0
    assert rows[1].elevation_gain_m == 0.0
    # 120 for the summit sample that opens the split, then 150 for the other ten: 147.
    assert rows[1].average_hr == 147


def test_a_missing_or_short_stream_gives_no_splits():
    assert splits(distance=None, time=None) == []
    assert splits(distance=[0], time=[1]) == []
    assert splits(distance=[0, 500], time=None) == []


def test_miles_when_asked():
    distance, time = straight(3_300, 1_200, step_m=100.0)
    rows = splits(distance=distance, time=time, unit="mi")
    assert len(rows) == 2
    assert all(abs(row.metres - 1609.344) < 1 for row in rows)
    payload = to_payload(rows, unit="mi")
    assert payload["unit"] == "mi"


def test_payload_says_strides_are_not_available():
    distance, time = straight(2_000, 600)
    payload = to_payload(splits(distance=distance, time=time))
    assert payload["strides_available"] is False
    assert payload["count"] == 2
    assert payload["splits"][0]["strides"] is None
    assert payload["splits"][0]["pace_s_per_km"] == 300.0

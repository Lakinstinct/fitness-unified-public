"""The climb rule: one module, two rules, and a default that changes nothing.

The two files used here are real: the GPX is the 7.3 km loop the activity screen was built
against, and the TCX is Garmin's own published sample export.
"""

from __future__ import annotations

from pathlib import Path

from app.modules.activities import climb
from app.modules.activities.parsers import gpx, tcx

FIXTURES = Path(__file__).parent / "fixtures"
GPX_FILE = Path("/tmp/run-morning.gpx")
TCX_FILE = FIXTURES / "garmin-sample.tcx"


def gpx_heights() -> list[float]:
    return gpx.parse(GPX_FILE.read_bytes()).streams["altitude"]


def tcx_heights() -> list[float]:
    return tcx.parse(TCX_FILE.read_bytes()).streams["altitude"]


def test_the_default_rule_is_todays_behaviour():
    """Nothing moves until somebody decides it should."""

    assert climb.Rule().name == climb.PER_STEP
    assert climb.Rule().threshold_for() == 0.5


def test_per_step_reproduces_the_stored_gpx_figure():
    """The 7.3 km loop has read 28.8 m up and 27.7 m down since it was first imported."""

    gain, loss = climb.per_step(gpx_heights())
    assert (gain, loss) == (28.8, 27.7)


def test_hysteresis_on_the_same_loop_is_balanced():
    """The number the elevation doc measured: 57.3 up and 57.3 down, because a loop closes."""

    gain, loss = climb.hysteresis(gpx_heights(), 5.0)
    assert (gain, loss) == (57.3, 57.3)


def test_a_steady_climb_in_small_steps_is_missed_by_per_step():
    """Fifty samples of 0.3 m: a real 15 m climb that the per-step rule cannot see."""

    heights = [100 + 0.3 * i for i in range(51)]
    assert climb.per_step(heights)[0] == 0.0
    # Two climbs of 5.1 m are counted; the last 4.8 m never clears the threshold from the point
    # it last counted at, which is what hysteresis means and why it under-reads slightly rather
    # than inventing metres.
    assert climb.hysteresis(heights, 5.0)[0] == 10.2


def test_noise_under_the_threshold_is_not_a_climb():
    heights = [100, 100.4, 99.8, 100.3, 99.9, 100.2]
    assert climb.per_step(heights)[0] == 0.0
    assert climb.hysteresis(heights, 5.0)[0] == 0.0


def test_hysteresis_is_far_less_sensitive_to_sampling_than_per_step():
    """The reason the rule matters: per-step reads the same file differently at each rate.

    Downsampling the GPX by ten takes the per-step figure from 28.8 m to 79.9 m, nearly three
    times as much climbing from the same hill. The hysteresis figure moves by a few metres.
    """

    heights = gpx_heights()
    dense_step = climb.per_step(heights)[0]
    sparse_step = climb.per_step(heights[::10])[0]
    dense_hyst = climb.hysteresis(heights, 5.0)[0]
    sparse_hyst = climb.hysteresis(heights[::10], 5.0)[0]
    assert sparse_step > dense_step * 2
    assert abs(sparse_hyst - dense_hyst) < 10


def test_both_parsers_ask_the_shared_module(monkeypatch):
    """Switching the setting changes what both formats store, which is the point of one module."""

    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "climb_rule", climb.HYSTERESIS, raising=False)
    monkeypatch.setattr(settings, "climb_threshold", 5.0, raising=False)

    gpx_activity = gpx.parse(GPX_FILE.read_bytes())
    assert float(gpx_activity.elevation_gain_m) == 57.3
    tcx_activity = tcx.parse(TCX_FILE.read_bytes())
    assert float(tcx_activity.elevation_gain_m) == 108.0


def test_an_unknown_rule_falls_back_to_todays():
    from app.core.config import get_settings

    settings = get_settings()
    original = getattr(settings, "climb_rule", climb.DEFAULT_RULE)
    try:
        settings.climb_rule = "something-else"
        assert climb.from_settings().name == climb.PER_STEP
    finally:
        settings.climb_rule = original


def tcx_streams():
    activity = tcx.parse(TCX_FILE.read_bytes())
    return activity.streams["altitude"], activity.streams["time"]


def test_upstream_endurain_rule_reproduces_their_published_numbers():
    """Their v0.22.2 rule, read from their source, on their own sample file: 60.8 up, 59.3 down.

    The smoothing is a centred ten-second mean (widened to ten sample gaps on a sparse file) and
    the counting is a 3 m hysteresis. Reproducing the figures to the decimal is the check that
    the implementation is theirs and not a lookalike.
    """

    heights, times = tcx_streams()
    gain, loss = climb.endurain(heights, times, 3.0)
    assert (gain, loss) == (60.8, 59.3)


def test_the_smoothing_window_widens_on_a_sparse_file():
    """Ten sample gaps, not ten seconds, once the gaps are longer than a second."""

    times = [i * 20.0 for i in range(30)]
    heights = [100 + (3.0 if i % 2 else 0.0) for i in range(30)]
    smoothed = climb.smooth_like_endurain(times, heights)
    # A 20 s recording gets a 200 s window, so each sample is the mean of a long run of its
    # neighbours (less near the two ends, which see one side only) and the 3 m alternation is
    # gone: no climb either way.
    assert max(smoothed) - min(smoothed) < 1.0
    assert climb.endurain(heights, times, 3.0) == (0.0, 0.0)


def test_the_three_rules_disagree_on_his_run_and_only_one_balances():
    """The 7.3 km loop under all three rules.

    A loop closes, so what went up comes back down. The upstream rule reads 55.0 up against
    61.0 down here: six metres of descent that never happened. The 5 m hysteresis reads 57.3 and
    57.3.
    """

    activity = gpx.parse(GPX_FILE.read_bytes())
    heights = activity.streams["altitude"]
    times = activity.streams["time"]
    assert climb.per_step(heights) == (28.8, 27.7)
    assert climb.hysteresis(heights, 5.0) == (57.3, 57.3)
    assert climb.endurain(heights, times, 3.0) == (55.0, 61.0)


def test_the_third_rule_can_be_selected(monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "climb_rule", climb.ENDUtrain, raising=False)
    monkeypatch.setattr(settings, "climb_threshold", 3.0, raising=False)
    assert climb.from_settings().name == climb.ENDUtrain
    assert float(tcx.parse(TCX_FILE.read_bytes()).elevation_gain_m) == 60.8

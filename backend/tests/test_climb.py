"""The climb rule: one module, three rules, and a default that changes nothing.

The TCX is Garmin's own published sample export. The GPX is committed beside it
(fixtures/morning-run.gpx, written by fixtures/make_gpx.py): a 7.2 km closed loop of 1,260
two-second fixes over two climbs. It replaces the run file this suite used to read from
/tmp/run-morning.gpx, which existed on one machine and made every other checkout fail. The
numbers below are this fixture's own; regenerate the file and they move with it.
"""

from __future__ import annotations

from pathlib import Path

from app.modules.activities import climb
from app.modules.activities.parsers import gpx, tcx

FIXTURES = Path(__file__).parent / "fixtures"
GPX_FILE = FIXTURES / "morning-run.gpx"
TCX_FILE = FIXTURES / "garmin-sample.tcx"


def gpx_heights() -> list[float]:
    return gpx.parse(GPX_FILE.read_bytes()).streams["altitude"]


def tcx_heights() -> list[float]:
    return tcx.parse(TCX_FILE.read_bytes()).streams["altitude"]


def test_the_default_rule_is_todays_behaviour():
    """Nothing moves until somebody decides it should."""

    assert climb.Rule().name == climb.PER_STEP
    assert climb.Rule().threshold_for() == 0.5


def test_per_step_under_reads_the_loop():
    """A smooth two-second recording: 7.8 m up and 8.4 m down out of a loop that climbs 200 m.

    Almost every step between two fixes is smaller than the 0.5 m threshold, so the rule that
    counts a step only when it clears the threshold sees almost none of the hill.
    """

    gain, loss = climb.per_step(gpx_heights())
    assert (gain, loss) == (7.8, 8.4)


def test_hysteresis_on_the_same_loop_is_near_balanced():
    """200.8 up and 205.5 down on a loop that closes: 4.7 m apart, against per-step's 0.6.

    Not exactly equal, and the residual is the point of measuring it: the last few metres of the
    descent never clear the 5 m threshold from the point the rule last counted at, so a closed
    loop always reads a little more down than up.
    """

    gain, loss = climb.hysteresis(gpx_heights(), 5.0)
    assert (gain, loss) == (200.8, 205.5)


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

    Downsampling the GPX by ten takes the per-step figure from 7.8 m to 202.7 m, twenty-six times
    as much climbing from the same hill, because ten seconds of a real climb clears the threshold
    every time. The hysteresis figure moves by 3.4 m.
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
    assert float(gpx_activity.elevation_gain_m) == 200.8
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


def test_the_three_rules_disagree_on_the_same_file():
    """One file, three rules, three answers.

    Per-step reads 7.8 m of climbing, the 5 m hysteresis 200.8 m, and upstream Endurain's rule
    196.7 m. That is the whole argument for one shared module with a rule you can name, rather
    than three importers each doing what its author did.
    """

    activity = gpx.parse(GPX_FILE.read_bytes())
    heights = activity.streams["altitude"]
    times = activity.streams["time"]
    assert climb.per_step(heights) == (7.8, 8.4)
    assert climb.hysteresis(heights, 5.0) == (200.8, 205.5)
    assert climb.endurain(heights, times, 3.0) == (196.7, 202.2)


def test_the_third_rule_can_be_selected(monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "climb_rule", climb.ENDUtrain, raising=False)
    monkeypatch.setattr(settings, "climb_threshold", 3.0, raising=False)
    assert climb.from_settings().name == climb.ENDUtrain
    assert float(tcx.parse(TCX_FILE.read_bytes()).elevation_gain_m) == 60.8

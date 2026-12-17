"""How much climbing a file records, and the two rules we know how to measure it with.

Both importers ask this module, so GPX and TCX answer the same question the same way and a change
of rule is a change in one place. Which rule runs is a setting (`FU_CLIMB_RULE`), and the default
is the per-step rule the GPX reader has always used, so nothing about an existing import moves
until somebody decides it should.

The two rules, on the same heights:

* ``per_step`` counts a rise when a single sample rises more than the threshold above the one
  before it, and otherwise ignores it. On a file sampled every second, a steady climb arrives in
  steps of a few centimetres, so almost nothing clears the bar and the total comes out far too
  low. It is the rule in use today.
* ``hysteresis`` counts a climb once the height has risen the threshold above the last height it
  counted from, then moves that reference up. A long steady climb is counted once, in full, and
  the noise between the counted points is not counted at all. This is the rule that keeps up with
  the climb and still balances up against down on a loop.

Both return (gain, loss) in metres, rounded to one decimal.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass

PER_STEP = "per_step"
HYSTERESIS = "hysteresis"
ENDUtrain = "endurain"
RULES = (PER_STEP, HYSTERESIS, ENDUtrain)

# Upstream Endurain's current rule, read from its own source at v0.22.2 (commit 674cb56,
# backend/app/modules/activities/computation.py): the heights are smoothed with a centred
# time-window mean, then counted with a 3 m hysteresis. The window is ten seconds, widened to
# ten sample gaps when the recording is sparser, so a 5 s file averages as many samples as a
# 1 Hz one.
ENDUtrain_SMOOTHING_SECONDS = 10.0
ENDUtrain_SMOOTHING_SAMPLES = 10
ENDUtrain_HYSTERESIS = 3.0

# Today's behaviour, exactly: half a metre of a single step.
DEFAULT_PER_STEP_THRESHOLD = 0.5
# The threshold measured for the hysteresis rule in docs/ELEVATION.md.
DEFAULT_HYSTERESIS_THRESHOLD = 5.0
DEFAULT_RULE = PER_STEP


@dataclass(frozen=True)
class Rule:
    """Which rule to run, and its threshold in metres."""

    name: str = DEFAULT_RULE
    threshold: float | None = None

    def threshold_for(self) -> float:
        if self.threshold is not None:
            return self.threshold
        if self.name == ENDUtrain:
            return ENDUtrain_HYSTERESIS
        if self.name == HYSTERESIS:
            return DEFAULT_HYSTERESIS_THRESHOLD
        return DEFAULT_PER_STEP_THRESHOLD


def _numbers(values) -> list[float]:
    out: list[float] = []
    for raw in values or []:
        try:
            out.append(float(raw))
        except (TypeError, ValueError):
            continue
    return out


def per_step(values, threshold: float = DEFAULT_PER_STEP_THRESHOLD) -> tuple[float, float]:
    """Count a rise or fall only when one sample moves more than the threshold."""

    heights = _numbers(values)
    gain = 0.0
    loss = 0.0
    if len(heights) < 2:
        return 0.0, 0.0
    previous = heights[0]
    for value in heights[1:]:
        delta = value - previous
        if delta > threshold:
            gain += delta
        elif delta < -threshold:
            loss += -delta
        # The reference moves every sample: this rule compares each step with the one before it,
        # which is exactly why a steady climb in small steps goes uncounted.
        previous = value
    return round(gain, 1), round(loss, 1)


def hysteresis(values, threshold: float = DEFAULT_HYSTERESIS_THRESHOLD) -> tuple[float, float]:
    """Count a climb once the height clears the threshold from the last counted point.

    The reference starts at the first sample and moves only when a count happens, so a climb that
    arrives in a hundred small steps is still one climb, and the small dips inside it are not
    counted as descent.
    """

    heights = _numbers(values)
    if len(heights) < 2:
        return 0.0, 0.0
    gain = 0.0
    loss = 0.0
    reference = heights[0]
    for value in heights[1:]:
        delta = value - reference
        if delta >= threshold:
            gain += delta
            reference = value
        elif delta <= -threshold:
            loss += -delta
            reference = value
    return round(gain, 1), round(loss, 1)


def smooth_like_endurain(times, values) -> list[float]:
    """A centred time-window mean, as upstream Endurain smooths a height series.

    Each sample becomes the mean of every sample within half the window either side of it, ends
    included, the window being ten seconds or ten sample gaps when the recording is sparser. The
    result is in the order given; the input need not be.
    """

    heights = _numbers(values)
    stamps = _numbers(times)
    if not heights:
        return []
    if len(stamps) != len(heights):
        stamps = list(range(len(heights)))
    order = sorted(range(len(stamps)), key=lambda i: stamps[i])
    instants = [stamps[i] for i in order]
    ordered = [heights[i] for i in order]
    prefix = [0.0]
    for value in ordered:
        prefix.append(prefix[-1] + value)
    gaps = [instants[i + 1] - instants[i] for i in range(len(instants) - 1)]
    sampling = sorted(gaps)[len(gaps) // 2] if gaps else 0.0
    half = max(ENDUtrain_SMOOTHING_SECONDS, ENDUtrain_SMOOTHING_SAMPLES * sampling) / 2
    smoothed = [0.0] * len(instants)
    for position, instant in enumerate(instants):
        first = bisect.bisect_left(instants, instant - half)
        last = bisect.bisect_right(instants, instant + half)
        smoothed[position] = (prefix[last] - prefix[first]) / (last - first)
    out = [0.0] * len(instants)
    for position, index in enumerate(order):
        out[index] = smoothed[position]
    return out


def endurain(values, times, threshold: float = ENDUtrain_HYSTERESIS) -> tuple[float, float]:
    """Upstream Endurain's rule: smooth the heights over a time window, then hysteresis."""

    smoothed = smooth_like_endurain(times, values)
    return hysteresis(smoothed, threshold)


def compute(values, rule: Rule | None = None, times=None) -> tuple[float, float]:
    """Run the configured rule over a stream of heights.

    `times` is only needed by the rule that smooths first; the others work from the heights alone.
    """

    chosen = rule or Rule()
    if chosen.name == ENDUtrain:
        return endurain(values, times, chosen.threshold_for())
    if chosen.name == HYSTERESIS:
        return hysteresis(values, chosen.threshold_for())
    return per_step(values, chosen.threshold_for())


def from_settings() -> Rule:
    """The rule the running server is configured to use."""

    from app.core.config import get_settings

    settings = get_settings()
    name = (getattr(settings, "climb_rule", DEFAULT_RULE) or DEFAULT_RULE).strip().lower()
    if name not in RULES:
        name = DEFAULT_RULE
    threshold = getattr(settings, "climb_threshold", None)
    return Rule(name=name, threshold=float(threshold) if threshold else None)

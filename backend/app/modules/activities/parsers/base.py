"""The shape every parser produces.

One dataclass per file format would force the importer to branch; instead each
parser returns the same structures, and the importer writes them once.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal


@dataclass
class ParsedLap:
    """One lap or interval."""

    index: int
    start_time: datetime | None = None
    elapsed_time_s: Decimal | None = None
    timer_time_s: Decimal | None = None
    distance_m: Decimal | None = None
    average_speed_mps: Decimal | None = None
    average_hr: int | None = None
    max_hr: int | None = None
    average_power: int | None = None
    average_cadence: int | None = None


@dataclass
class ParsedTitle:
    """An exercise name carried in the file, keyed the way FIT keys it."""

    exercise_category: int | None
    exercise_name: int | None
    wkt_step_name: str


@dataclass
class ParsedSet:
    """One strength set as the file described it."""

    index: int
    duration_s: Decimal | None = None
    repetitions: int | None = None
    weight_kg: Decimal | None = None
    set_type: str | None = None
    start_time: datetime | None = None
    category: int | None = None
    category_subtype: int | None = None
    exercise_name: str | None = None


@dataclass
class ParsedStep:
    """A planned workout step."""

    message_index: int | None = None
    duration_type: str | None = None
    duration_value: Decimal | None = None
    target_type: str | None = None
    target_value: Decimal | None = None
    intensity: str | None = None
    notes: str | None = None
    exercise_weight: Decimal | None = None
    exercise_category: int | None = None
    exercise_name: int | None = None


@dataclass
class ParsedActivity:
    """Everything a file says about one activity."""

    source: str
    activity_type: str = "other"
    name: str | None = None
    start_time: datetime | None = None
    end_time: datetime | None = None
    timezone: str | None = None
    distance_m: Decimal | None = None
    total_elapsed_time_s: Decimal | None = None
    total_timer_time_s: Decimal | None = None
    elevation_gain_m: Decimal | None = None
    elevation_loss_m: Decimal | None = None
    average_speed_mps: Decimal | None = None
    max_speed_mps: Decimal | None = None
    average_hr: int | None = None
    max_hr: int | None = None
    average_power: int | None = None
    max_power: int | None = None
    average_cadence: int | None = None
    max_cadence: int | None = None
    calories: int | None = None
    tracker_manufacturer: str | None = None
    tracker_model: str | None = None

    laps: list[ParsedLap] = field(default_factory=list)
    sets: list[ParsedSet] = field(default_factory=list)
    titles: list[ParsedTitle] = field(default_factory=list)
    steps: list[ParsedStep] = field(default_factory=list)
    # stream name -> values, all the same length, aligned to ``streams["time"]``
    streams: dict[str, list] = field(default_factory=dict)


class ParseError(Exception):
    """The file could not be read as the format it claimed."""

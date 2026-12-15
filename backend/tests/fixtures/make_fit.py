"""Build a realistic strength FIT file for the import tests.

Written with Garmin's own SDK (``garmin-fit-sdk``), so the fixture is a real FIT
file, not a hand-rolled byte string: three exercises, three sets each, mixed
weights and reps, one bodyweight set with zero weight, and one timed hold.

Run::

    python tests/fixtures/make_fit.py tests/fixtures/strength.fit
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone

from garmin_fit_sdk import Encoder

FIT_EPOCH = datetime(1989, 12, 31, tzinfo=timezone.utc)

# FIT's exercise category enum, as the profile defines it.
CATEGORY_BENCH_PRESS = 0
CATEGORY_CURL = 7
CATEGORY_SQUAT = 28

SET_TYPE_REST = 0
SET_TYPE_ACTIVE = 1

SPORT_TRAINING = 10  # Profile: sport = training
SUB_SPORT_STRENGTH_TRAINING = 20


def _stamp(moment: datetime) -> int:
    return int((moment - FIT_EPOCH).total_seconds())


def build(path: str) -> None:
    """Write the fixture."""

    start = datetime(2026, 12, 14, 18, 0, tzinfo=timezone.utc)
    encoder = Encoder()

    encoder.write_mesg(
        {
            "mesg_num": 0,  # file_id
            "type": 4,  # activity
            "manufacturer": 1,  # garmin
            "product": 1,
            "serial_number": 1234567890,
            "time_created": _stamp(start),
        }
    )

    exercises = [
        ("Bench Press", CATEGORY_BENCH_PRESS, 0, [(60.0, 10), (70.0, 8), (82.5, 5)]),
        ("Barbell Curl", CATEGORY_CURL, 1, [(25.0, 12), (27.5, 10), (30.0, 8)]),
        ("Back Squat", CATEGORY_SQUAT, 2, [(80.0, 8), (90.0, 6), (0.0, 20)]),
    ]

    for index, (name, category, code, sets) in enumerate(exercises):
        encoder.write_mesg(
            {
                "mesg_num": 264,  # exercise_title
                "message_index": index,
                "exercise_category": category,
                "exercise_name": code,
                "wkt_step_name": name,
            }
        )

    clock = start
    set_index = 0
    for name, category, code, sets in exercises:
        for weight, reps in sets:
            set_start = clock
            duration = 45.0
            encoder.write_mesg(
                {
                    "mesg_num": 225,  # set
                    "timestamp": _stamp(clock + timedelta(seconds=duration)),
                    "start_time": _stamp(set_start),
                    "duration": duration,
                    "repetitions": reps,
                    "weight": weight,
                    "set_type": SET_TYPE_ACTIVE,
                    "category": category,
                    "category_subtype": code,
                    "message_index": set_index,
                }
            )
            # Rest after the set, the way a watch records it.
            encoder.write_mesg(
                {
                    "mesg_num": 225,
                    "timestamp": _stamp(clock + timedelta(seconds=duration + 90)),
                    "start_time": _stamp(clock + timedelta(seconds=duration)),
                    "duration": 90.0,
                    "set_type": SET_TYPE_REST,
                    "category": category,
                    "category_subtype": code,
                    "message_index": set_index + 1,
                }
            )
            set_index += 2
            clock += timedelta(seconds=duration + 90)

    total = int((clock - start).total_seconds())

    encoder.write_mesg(
        {
            "mesg_num": 18,  # session
            "timestamp": _stamp(clock),
            "start_time": _stamp(start),
            "sport": SPORT_TRAINING,
            "sub_sport": SUB_SPORT_STRENGTH_TRAINING,
            "total_elapsed_time": float(total),
            "total_timer_time": float(total),
            "total_calories": 240,
            "avg_heart_rate": 118,
            "max_heart_rate": 141,
            "first_lap_index": 0,
            "num_laps": 1,
            "event": 0,
            "event_type": 1,
        }
    )
    encoder.write_mesg(
        {
            "mesg_num": 19,  # lap
            "timestamp": _stamp(clock),
            "start_time": _stamp(start),
            "total_elapsed_time": float(total),
            "total_timer_time": float(total),
            "avg_heart_rate": 118,
            "max_heart_rate": 141,
            "message_index": 0,
        }
    )
    encoder.write_mesg(
        {
            "mesg_num": 34,  # activity
            "timestamp": _stamp(clock),
            "total_timer_time": float(total),
            "num_sessions": 1,
            "type": 0,
            "event": 0,
            "event_type": 1,
        }
    )

    with open(path, "wb") as handle:
        handle.write(encoder.close())


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "strength.fit"
    build(target)
    print(f"wrote {target}")

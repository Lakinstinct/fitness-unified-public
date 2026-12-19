"""Fill in the place of activities imported before the field existed.

    python -m app.scripts.backfill_places            # every activity without a place
    python -m app.scripts.backfill_places --limit 50 # one batch, then look again
    python -m app.scripts.backfill_places --dry-run  # say what it would look up

Why a command and not part of the migration: a migration must not call the network,
and Nominatim asks for one request a second, so a database with a few hundred
activities takes a few minutes. The lookup is cached per rounded start point
(geocode_places), so a hundred runs that all began at the same park cost one
request and the rest are free.

Safe to stop and start. It only ever writes a place, never clears one, and a
lookup that fails leaves the activity as it was for the next run.
"""

from __future__ import annotations

import argparse

from sqlalchemy import func, select

from app.core.db import get_session_factory
from app.modules.activities import geocode
from app.modules.activities.models import Activity, ActivityStream


def _first_position(db, activity_id) -> tuple[float, float] | None:
    """The first usable position of one stored activity, from its latlng stream."""

    stream = db.scalar(
        select(ActivityStream).where(
            ActivityStream.activity_id == activity_id,
            ActivityStream.stream_type == "latlng",
        )
    )
    if stream is None:
        return None
    return geocode.first_position_of(stream.values)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--limit", type=int, default=0, help="stop after this many activities")
    parser.add_argument(
        "--dry-run", action="store_true", help="list what would be looked up, change nothing"
    )
    args = parser.parse_args(argv)

    session = get_session_factory()()
    try:
        query = (
            select(Activity)
            .where(Activity.place.is_(None), Activity.deleted_at.is_(None))
            .order_by(Activity.start_time.desc())
        )
        if args.limit:
            query = query.limit(args.limit)
        activities = list(session.scalars(query))

        found = 0
        empty = 0
        from_cache = 0
        no_position = 0
        for activity in activities:
            position = _first_position(session, activity.id)
            if position is None:
                no_position += 1
                continue
            known, _ = geocode.cached(session, position[0], position[1])
            if known:
                from_cache += 1
            if args.dry_run:
                state = "cached" if known else "would look up"
                print(f"  {activity.start_time:%Y-%m-%d %H:%M} {activity.name}: {position} ({state})")
                continue
            place = geocode.place_for(session, position[0], position[1])
            if place:
                activity.place = place
                session.add(activity)
                session.commit()
                found += 1
            else:
                empty += 1

        print(
            f"activities {len(activities)}: places written {found}, "
            f"no answer {empty}, no position in the file {no_position}, "
            f"cells already cached {from_cache}"
        )
        if not args.dry_run:
            left = session.scalar(
                select(func.count())
                .select_from(Activity)
                .where(Activity.place.is_(None), Activity.deleted_at.is_(None))
            )
            print(f"still without a place: {left or 0}")
    finally:
        session.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

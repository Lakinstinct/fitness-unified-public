"""Pull his Garmin activities into the merged database.

Run it by hand, on the machine that holds the database:

    GARMIN_EMAIL=you@example.com GARMIN_PASSWORD=... \\
      python -m app.scripts.garmin_import --user lakshan --since 2026-11-01

    # with MFA, one code for this run only
    GARMIN_MFA=123456 python -m app.scripts.garmin_import --user lakshan

What it does: signs in to Garmin Connect with the community client (MIT), lists
the activities in the window, downloads each one's original FIT (TCX when Garmin
has no original) and runs it through the same importer the web upload uses, so
laps, streams and sets land exactly as they would from a file he dropped in.

What it does not do: store the password. Garmin's own session tokens are cached
under the data directory; the password is read from the environment and forgotten
when the process ends.

Why a command and not a settings screen: a password typed into a web form would
have to be stored somewhere to be used on a schedule, and this project keeps no
third-party password. A scheduled job that needs one is the next step, and it
belongs with a vault, not with a database column.
"""

from __future__ import annotations

import argparse
import os
import sys
import uuid
from datetime import date

from sqlalchemy import select

from app.core.db import get_session_factory
from app.modules.activities import importer
from app.modules.activities.parsers import registry
from app.modules.activities.parsers.base import ParseError
from app.modules.integrations import garmin as garmin_api
from app.modules.users.models import User


def _user(db, name: str) -> User:
    user = db.scalar(select(User).where(User.username == name))
    if user is None:
        raise SystemExit(f"no user named {name}")
    return user


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--user", required=True, help="the merged account the activities belong to")
    parser.add_argument("--since", help="YYYY-MM-DD; defaults to the last 30 days")
    parser.add_argument("--until", help="YYYY-MM-DD; defaults to today")
    parser.add_argument("--limit", type=int, default=0, help="import at most this many, newest first")
    parser.add_argument("--dry-run", action="store_true", help="list what would be imported, change nothing")
    args = parser.parse_args(argv)

    email = os.environ.get("GARMIN_EMAIL")
    password = os.environ.get("GARMIN_PASSWORD")
    mfa = os.environ.get("GARMIN_MFA") or None
    if not email or not password:
        print(
            "Set GARMIN_EMAIL and GARMIN_PASSWORD for this run.\n"
            "They are not stored: the client caches Garmin's own session tokens instead.",
            file=sys.stderr,
        )
        return 2

    since = date.fromisoformat(args.since) if args.since else garmin_api.default_since()
    until = date.fromisoformat(args.until) if args.until else date.today()

    try:
        client = garmin_api.client(email, password, mfa)
    except garmin_api.GarminUnavailable as problem:
        print(problem, file=sys.stderr)
        return 3

    rows = garmin_api.activities(client, since, until)
    if args.limit:
        rows = rows[: args.limit]
    print(f"{len(rows)} activities between {since} and {until}")
    if args.dry_run:
        for row in rows:
            print(f"  {row.get('startTimeLocal')}  {row.get('activityType', {}).get('typeKey', '?')}  {row.get('activityId')}")
        return 0

    imported = duplicates = failed = 0
    factory = get_session_factory()
    with factory() as db:
        user = _user(db, args.user)
        for row in rows:
            activity_id = row.get("activityId")
            when = row.get("startTimeLocal")
            kind = (row.get("activityType") or {}).get("typeKey", "activity")
            try:
                data, extension = garmin_api.activity_file(client, activity_id)
            except garmin_api.GarminUnavailable as problem:
                print(f"  {when} {kind}: {problem}")
                failed += 1
                continue
            filename = f"garmin-{activity_id}.{extension}"
            try:
                parsed = registry.parse(registry.detect(filename, None, data), data)
            except ParseError as problem:
                print(f"  {when} {kind}: not a file the importer knows ({problem})")
                failed += 1
                continue
            key = importer.content_key(data)
            existing = db.scalar(
                select(importer.Activity).where(
                    importer.Activity.user_id == user.id, importer.Activity.dedup_key == key
                )
            )
            if existing is not None:
                duplicates += 1
                continue
            importer.persist(db, user.id, parsed, key)
            db.commit()
            imported += 1
            print(f"  {when} {kind}: imported")

    print(f"imported {imported}, already there {duplicates}, failed {failed}")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Seed the exercise catalogue from openGym's own files.

Usage::

    python -m app.scripts.seed_exercises --catalogue /path/to/openGym/catalogue

Only the text fields are read. openGym's exercise media is licensed to openGym
alone and is deliberately not imported.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sqlalchemy import select

import app.models  # noqa: F401  (registers every table)
from app.core.db import get_session_factory
from app.modules.exercises.models import Exercise


def load_catalogue(directory: Path) -> list[dict]:
    """Read every exercise JSON file in a directory."""

    rows: list[dict] = []
    for path in sorted(directory.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not data.get("id") or not data.get("name"):
            continue
        rows.append(data)
    return rows


def seed(directory: Path, batch: int = 500) -> int:
    """Insert or update the catalogue. Returns how many rows were written."""

    rows = load_catalogue(directory)
    session = get_session_factory()()
    written = 0
    try:
        existing = {
            row_id
            for row_id in session.scalars(
                select(Exercise.id).where(Exercise.owner_user_id.is_(None))
            )
        }
        for data in rows:
            row = session.get(Exercise, str(data["id"]))
            if row is None:
                row = Exercise(id=str(data["id"]), owner_user_id=None)
            elif row.owner_user_id is not None:
                continue
            row.name = data["name"]
            row.body_part = data.get("bodyPart")
            row.equipment = data.get("equipment")
            row.target = data.get("target")
            row.secondary_muscles = data.get("secondaryMuscles") or []
            row.category = data.get("category")
            row.description = data.get("description")
            row.instructions = data.get("instructions") or []
            row.source = data.get("textSource")
            row.is_custom = False
            session.add(row)
            written += 1
            if written % batch == 0:
                session.commit()
        session.commit()
    finally:
        session.close()
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--catalogue",
        required=True,
        help="Path to openGym's catalogue/exercises directory",
    )
    args = parser.parse_args(argv)
    directory = Path(args.catalogue)
    if not directory.is_dir():
        print(f"not a directory: {directory}", file=sys.stderr)
        return 2
    count = seed(directory)
    print(f"seeded {count} exercises from {directory}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""activity place, and the cache behind it

The header line Endurain has and we did not: "BENGALURU, INDIA". The place is
reverse-geocoded once at import from the activity's first position and stored on
the row, so the screen never waits on a lookup.

geocode_places is the cache that keeps that affordable: one row per rounded start
point (three decimals, about 110 m), so every morning run from the same park costs
one request ever, not one request a day. A row with an empty place means the
geocoder was asked and had nothing there.

Revision ID: a3f9c21b7d40
Revises: c8e2d3f4a5b6
Create Date: 2026-12-17 17:40:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = 'a3f9c21b7d40'
down_revision: str | None = 'c8e2d3f4a5b6'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('activities', sa.Column('place', sa.String(length=160), nullable=True))
    op.create_table(
        'geocode_places',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('lat', sa.Numeric(precision=8, scale=3), nullable=False),
        sa.Column('lon', sa.Numeric(precision=9, scale=3), nullable=False),
        sa.Column('place', sa.String(length=160), nullable=True),
        sa.Column('source', sa.String(length=24), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_geocode_places')),
        sa.UniqueConstraint('lat', 'lon', name='uq_geocode_places_cell'),
    )


def downgrade() -> None:
    op.drop_table('geocode_places')
    op.drop_column('activities', 'place')

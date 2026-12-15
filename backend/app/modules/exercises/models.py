"""The exercise catalogue.

The seed data comes from openGym's own catalogue (``catalogue/exercises/*.json``):
id, name, body part, equipment, target, secondary muscles, category,
description and instructions. openGym's exercise media is licensed to openGym
alone and is not copied here; see NOTICE.md.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin


class Exercise(TimestampMixin, Base):
    """One exercise: a catalogue entry, or a user's own."""

    __tablename__ = "exercises"

    # Catalogue ids are openGym's own four-digit strings, kept verbatim so a
    # routine exported from either side still names the same movement.
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )

    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    body_part: Mapped[str | None] = mapped_column(String(60), index=True)
    equipment: Mapped[str | None] = mapped_column(String(60), index=True)
    target: Mapped[str | None] = mapped_column(String(60))
    secondary_muscles: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    category: Mapped[str | None] = mapped_column(String(60))
    description: Mapped[str | None] = mapped_column(Text)
    instructions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    is_custom: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # The catalogue's own provenance: "exercisedb" in openGym's files.
    source: Mapped[str | None] = mapped_column(String(40))

    __table_args__ = (
        Index("ix_exercises_owner_name", "owner_user_id", "name"),
    )

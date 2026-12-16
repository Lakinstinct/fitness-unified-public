"""Trainer sharing: codes, grants, the consents behind them, and the member's log.

The shapes follow openGym's ``api/trainers/org-store.js`` and ``api/share-log.js``
field for field, because its member screens read them as written. What changes is
where they live: rows in this database instead of one JSON document per member.

Two rules are structural here rather than policed in code:

- a code is stored as a hash, never as the code itself, so the database cannot be
  read for working invitations;
- a consent is a row that names the version and hash of the text the member agreed
  to, and it is never updated in place: changing scopes writes a new consent and
  revokes the old one, so what was agreed to on a given day stays provable.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin

# openGym's ids are short prefixed strings ('gr_', 'k_', 'c_', 'l_'), and its client
# treats them as opaque. Keeping the prefix keeps a log line readable in a bug report.
GRANT_KINDS = ("trainer", "lead")
GRANT_STATUSES = ("pending", "active", "ended")


class ShareCode(TimestampMixin, Base):
    """An invitation a trainer shows once. Only its hash is kept."""

    __tablename__ = "share_codes"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    kind: Mapped[str] = mapped_column(String(8), nullable=False, default="trainer")
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Gyms are phase 4; the column exists so a gym code slots in without a migration
    # of the codes table.
    gym_id: Mapped[str | None] = mapped_column(String(32))
    uses: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_uses: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ShareGrant(TimestampMixin, Base):
    """One connection: a member, a trainer, and what the member lets them see or change."""

    __tablename__ = "share_grants"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    member_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(8), nullable=False, default="trainer")
    # A trainer's user id. A gym lead's row names the gym here, which is why it is text.
    grantee_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    gym_id: Mapped[str | None] = mapped_column(String(32))
    scopes: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(8), nullable=False, default="pending", index=True)
    consent_id: Mapped[str | None] = mapped_column(String(32))
    pair_id: Mapped[str | None] = mapped_column(String(32))
    ended_by: Mapped[str | None] = mapped_column(String(16))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index("ix_share_grants_member_status", "member_id", "status"),
        Index("ix_share_grants_grantee_status", "grantee_id", "status"),
    )


class ShareConsent(TimestampMixin, Base):
    """What a member agreed to, in the words they read, at the version they read them."""

    __tablename__ = "share_consents"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    member_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    v: Mapped[int] = mapped_column(Integer, nullable=False)
    hash: Mapped[str] = mapped_column(String(64), nullable=False)
    lang: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    scopes: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ShareLogEntry(TimestampMixin, Base):
    """One line of the member's sharing log. Only the member reads it."""

    __tablename__ = "share_log"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    member_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    ev: Mapped[str] = mapped_column(String(32), nullable=False)
    actor: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    peer: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    cat: Mapped[str | None] = mapped_column(String(32))
    grant_id: Mapped[str | None] = mapped_column(String(32))
    # A look is folded into one line per day, person and category.
    day: Mapped[str | None] = mapped_column(String(10))
    n: Mapped[int | None] = mapped_column(Integer)
    last: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    msg: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        UniqueConstraint("id", name="uq_share_log_id"),
        Index("ix_share_log_member_at", "member_id", "at"),
    )


class ShareChange(TimestampMixin, Base):
    """One change a trainer made to a member's training, with what it takes to undo it.

    Upstream keeps this in the member's sharing document (``log.addUndo``); here it is a
    row, because the inverse is the member's only way back and has to survive a restart.
    The inverse is what the ops reported when they ran: the entries as they were, and the
    fingerprint of what they became, so an undo can say "you changed it since".
    """

    __tablename__ = "share_changes"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    member_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    by: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    grant_id: Mapped[str | None] = mapped_column(String(32))
    # A change the member accepted from a suggestion, rather than one applied directly.
    accepted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    cats: Mapped[list[str] | None] = mapped_column(JSON)
    summary: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    inverse: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    touched: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    fp: Mapped[dict[str, str] | None] = mapped_column(JSON)
    undone_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index("ix_share_changes_member_at", "member_id", "at"),
    )


INBOX_KINDS = ("suggest", "comment", "notice", "offer")
INBOX_STATUSES = ("open", "accepted", "declined", "read", "expired", "lapsed")


class ShareInbox(TimestampMixin, Base):
    """One thing waiting in the member's inbox: a suggestion, a comment, a notice.

    Upstream keeps these in the member's sharing document (``share-log.js addInbox``);
    here they are rows, because a suggestion is a proposal the member answers days later
    and it must not depend on a document that has been rewritten since. A suggestion keeps
    the operations it would run, so accepting it applies exactly what the trainer saw.
    """

    __tablename__ = "share_inbox"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    member_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    status: Mapped[str] = mapped_column(String(8), nullable=False, default="open")
    seen: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Who it is from: {kind: 'trainer', id, name}.
    by: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    grant_id: Mapped[str | None] = mapped_column(String(32))
    # A suggestion's proposal, checked when it was made.
    ops: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    summary: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    cats: Mapped[list[str] | None] = mapped_column(JSON)
    # A trainer's own words, and what a comment is about.
    message: Mapped[str | None] = mapped_column(Text)
    text: Mapped[str | None] = mapped_column(Text)
    about: Mapped[str | None] = mapped_column(String(120))
    workout_id: Mapped[str | None] = mapped_column(String(80))
    workout: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index("ix_share_inbox_member_at", "member_id", "at"),
        Index("ix_share_inbox_member_status", "member_id", "status"),
    )

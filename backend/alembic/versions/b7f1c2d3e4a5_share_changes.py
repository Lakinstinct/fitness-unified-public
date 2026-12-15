"""the member's undo of a trainer's change

Revision ID: b7f1c2d3e4a5
Revises: a4edc0a39756
Create Date: 2026-12-16 05:20:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = 'b7f1c2d3e4a5'
down_revision: str | None = 'a4edc0a39756'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'share_changes',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('member_id', sa.Uuid(), nullable=False),
        sa.Column('at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('by', sa.JSON(), nullable=True),
        sa.Column('grant_id', sa.String(length=32), nullable=True),
        sa.Column('accepted', sa.Boolean(), nullable=False),
        sa.Column('cats', sa.JSON(), nullable=True),
        sa.Column('summary', sa.JSON(), nullable=True),
        sa.Column('inverse', sa.JSON(), nullable=True),
        sa.Column('touched', sa.JSON(), nullable=True),
        sa.Column('fp', sa.JSON(), nullable=True),
        sa.Column('undone_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['member_id'], ['users.id'], name=op.f('fk_share_changes_member_id_users'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_share_changes')),
    )
    op.create_index(op.f('ix_share_changes_member_id'), 'share_changes', ['member_id'], unique=False)
    op.create_index(op.f('ix_share_changes_at'), 'share_changes', ['at'], unique=False)
    op.create_index('ix_share_changes_member_at', 'share_changes', ['member_id', 'at'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_share_changes_member_at', table_name='share_changes')
    op.drop_index(op.f('ix_share_changes_at'), table_name='share_changes')
    op.drop_index(op.f('ix_share_changes_member_id'), table_name='share_changes')
    op.drop_table('share_changes')

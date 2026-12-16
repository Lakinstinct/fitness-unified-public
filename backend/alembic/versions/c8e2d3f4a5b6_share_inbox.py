"""the member's inbox: suggestions and comments from a trainer

Revision ID: c8e2d3f4a5b6
Revises: b7f1c2d3e4a5
Create Date: 2026-12-16 06:12:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = 'c8e2d3f4a5b6'
down_revision: str | None = 'b7f1c2d3e4a5'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'share_inbox',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('member_id', sa.Uuid(), nullable=False),
        sa.Column('at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('kind', sa.String(length=8), nullable=False),
        sa.Column('status', sa.String(length=8), nullable=False),
        sa.Column('seen', sa.Boolean(), nullable=False),
        sa.Column('by', sa.JSON(), nullable=True),
        sa.Column('grant_id', sa.String(length=32), nullable=True),
        sa.Column('ops', sa.JSON(), nullable=True),
        sa.Column('summary', sa.JSON(), nullable=True),
        sa.Column('cats', sa.JSON(), nullable=True),
        sa.Column('message', sa.Text(), nullable=True),
        sa.Column('text', sa.Text(), nullable=True),
        sa.Column('about', sa.String(length=120), nullable=True),
        sa.Column('workout_id', sa.String(length=80), nullable=True),
        sa.Column('workout', sa.JSON(), nullable=True),
        sa.Column('answered_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['member_id'], ['users.id'], name=op.f('fk_share_inbox_member_id_users'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_share_inbox')),
    )
    op.create_index(op.f('ix_share_inbox_member_id'), 'share_inbox', ['member_id'], unique=False)
    op.create_index(op.f('ix_share_inbox_at'), 'share_inbox', ['at'], unique=False)
    op.create_index('ix_share_inbox_member_at', 'share_inbox', ['member_id', 'at'], unique=False)
    op.create_index('ix_share_inbox_member_status', 'share_inbox', ['member_id', 'status'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_share_inbox_member_status', table_name='share_inbox')
    op.drop_index('ix_share_inbox_member_at', table_name='share_inbox')
    op.drop_index(op.f('ix_share_inbox_at'), table_name='share_inbox')
    op.drop_index(op.f('ix_share_inbox_member_id'), table_name='share_inbox')
    op.drop_table('share_inbox')

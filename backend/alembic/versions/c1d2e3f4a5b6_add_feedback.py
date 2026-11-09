"""add feedback_messages

Kontaktformular statt mailto: Nachrichten werden gespeichert, damit sie auch
bei einem SMTP-Fehler nicht verloren gehen.

Revision ID: c1d2e3f4a5b6
Revises: b7c8d9e0f1a2
Create Date: 2026-11-09 21:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'c1d2e3f4a5b6'
down_revision: Union[str, None] = 'b7c8d9e0f1a2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'feedback_messages',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('name', sa.String(120), nullable=True),
        sa.Column('email', sa.String(255), nullable=True),
        sa.Column('category', sa.String(40), nullable=False, server_default='allgemein'),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('context', sa.String(120), nullable=True),
        sa.Column('ip_hash', sa.String(64), nullable=True),
        sa.Column('status', sa.String(20), nullable=False, server_default='neu'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_feedback_messages_created_at', 'feedback_messages', ['created_at'])
    op.create_index('ix_feedback_messages_ip_hash', 'feedback_messages', ['ip_hash'])


def downgrade() -> None:
    op.drop_index('ix_feedback_messages_ip_hash', table_name='feedback_messages')
    op.drop_index('ix_feedback_messages_created_at', table_name='feedback_messages')
    op.drop_table('feedback_messages')

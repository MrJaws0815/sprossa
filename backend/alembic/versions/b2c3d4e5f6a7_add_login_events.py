"""Login-Events und users.last_login_at fuer die KPI-Auswertung.

Revision ID: b2c3d4e5f6a7
Revises: f1b2c3d4e5f6
Create Date: 2026-12-01

Hintergrund: Das interne Dashboard kannte bisher nur Traffic und Waitlist.
Nach dem Beta-Start braucht es Produkt-KPIs (Registrierungen, Logins, aktive
Nutzer). Dafuer wird jeder erfolgreiche Login als Ereignis gespeichert
(ohne IP/User-Agent) und der letzte Login direkt am Nutzer vermerkt.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, Sequence[str], None] = "f1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "login_event",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_login_event_user_id", "login_event", ["user_id"])
    op.create_index("ix_login_event_created_at", "login_event", ["created_at"])
    # Bestehende Konten: letzter bekannter Aktivitaetszeitpunkt = Registrierung
    # (damit "aktive Nutzer" vor dem ersten neuen Login nicht bei 0 steht).
    op.execute(
        "UPDATE users SET last_login_at = created_at WHERE last_login_at IS NULL"
    )


def downgrade() -> None:
    op.drop_index("ix_login_event_created_at", table_name="login_event")
    op.drop_index("ix_login_event_user_id", table_name="login_event")
    op.drop_table("login_event")
    op.drop_column("users", "last_login_at")

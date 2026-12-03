"""Add encrypted profile fields and authentication audit events.

Revision ID: 20261203_0004
Revises: 20261203_0003
"""

import sqlalchemy as sa
from alembic import op

revision = "20261203_0004"
down_revision = "20261203_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("auth_users", sa.Column("name_ciphertext", sa.Text(), nullable=True))
    op.add_column("auth_users", sa.Column("email_ciphertext", sa.Text(), nullable=True))
    op.add_column(
        "auth_users",
        sa.Column("email_lookup_hash", sa.String(length=64), nullable=True),
    )
    op.add_column("auth_users", sa.Column("updated_at", sa.String(), nullable=True))
    op.execute("UPDATE auth_users SET updated_at = created_at WHERE updated_at IS NULL")
    op.create_index(
        "uq_auth_users_email_lookup_hash",
        "auth_users",
        ["email_lookup_hash"],
        unique=True,
    )
    op.create_table(
        "auth_audit_events",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("actor", sa.String(length=128), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("target_user_id", sa.String(), nullable=False),
        sa.Column("details_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(
            ["target_user_id"],
            ["auth_users.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_auth_audit_events_action",
        "auth_audit_events",
        ["action"],
    )
    op.create_index(
        "ix_auth_audit_events_target_user_id",
        "auth_audit_events",
        ["target_user_id"],
    )
    op.create_index(
        "ix_auth_audit_events_created_at",
        "auth_audit_events",
        ["created_at"],
    )


def downgrade() -> None:
    raise RuntimeError(
        "Automatic downgrade is disabled to preserve encrypted user profiles and audit events"
    )

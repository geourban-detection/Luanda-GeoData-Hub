"""Add authorization role to local user accounts.

Revision ID: 20261203_0003
Revises: 20261203_0002
"""

import sqlalchemy as sa
from alembic import op

revision = "20261203_0003"
down_revision = "20261203_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "auth_users",
        sa.Column(
            "role",
            sa.String(length=16),
            nullable=False,
            server_default="viewer",
        ),
    )
    op.alter_column("auth_users", "role", server_default=None)
    op.create_check_constraint(
        "ck_auth_users_role",
        "auth_users",
        "role IN ('admin', 'operator', 'viewer')",
    )


def downgrade() -> None:
    raise RuntimeError(
        "Automatic downgrade is disabled to preserve user authorization state"
    )

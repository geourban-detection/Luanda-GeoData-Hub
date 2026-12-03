"""Create the relational PostGIS catalog.

Revision ID: 20261203_0001
Revises:
"""

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry
from sqlalchemy.dialects import postgresql

revision = "20261203_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.create_table(
        "scenes",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column(
            "geometry",
            Geometry(geometry_type="GEOMETRY", srid=4326, spatial_index=False),
        ),
        sa.Column("acquired_at", sa.String()),
        sa.Column("updated_at", sa.String(), nullable=False),
    )
    op.create_index("ix_scenes_source", "scenes", ["source"])
    op.create_index("ix_scenes_acquired_at", "scenes", ["acquired_at"])
    op.create_index(
        "idx_scenes_geometry",
        "scenes",
        ["geometry"],
        postgresql_using="gist",
    )

    op.create_table(
        "acquisitions",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "scene_id",
            sa.String(),
            sa.ForeignKey("scenes.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("idempotency_key", sa.String(), unique=True),
        sa.Column("updated_at", sa.String(), nullable=False),
    )
    op.create_index("ix_acquisitions_scene_id", "acquisitions", ["scene_id"])
    op.create_index("ix_acquisitions_status", "acquisitions", ["status"])
    op.create_index("ix_acquisitions_updated_at", "acquisitions", ["updated_at"])

    op.create_table(
        "composites",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("idempotency_key", sa.String(), unique=True),
        sa.Column("updated_at", sa.String(), nullable=False),
    )
    op.create_index("ix_composites_status", "composites", ["status"])
    op.create_index("ix_composites_updated_at", "composites", ["updated_at"])

    op.create_table(
        "composite_scenes",
        sa.Column(
            "composite_id",
            sa.String(),
            sa.ForeignKey("composites.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "scene_id",
            sa.String(),
            sa.ForeignKey("scenes.id", ondelete="RESTRICT"),
            primary_key=True,
        ),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.UniqueConstraint("composite_id", "scene_id"),
    )
    op.create_index(
        "ix_composite_scenes_scene_id",
        "composite_scenes",
        ["scene_id"],
    )

    op.create_table(
        "analyses",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "earlier_scene_id",
            sa.String(),
            sa.ForeignKey("scenes.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "later_scene_id",
            sa.String(),
            sa.ForeignKey("scenes.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("index_name", sa.String(), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("idempotency_key", sa.String(), unique=True),
        sa.Column("updated_at", sa.String(), nullable=False),
    )
    op.create_index("ix_analyses_earlier_scene_id", "analyses", ["earlier_scene_id"])
    op.create_index("ix_analyses_later_scene_id", "analyses", ["later_scene_id"])
    op.create_index("ix_analyses_status", "analyses", ["status"])
    op.create_index("ix_analyses_updated_at", "analyses", ["updated_at"])


def downgrade() -> None:
    raise RuntimeError(
        "Automatic downgrade is disabled to protect catalog data; "
        "restore a verified database backup instead"
    )

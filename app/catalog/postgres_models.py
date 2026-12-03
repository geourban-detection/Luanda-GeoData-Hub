from __future__ import annotations

from geoalchemy2 import Geometry
from sqlalchemy import (
    JSON,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

GeometryStorage = LargeBinary().with_variant(
    Geometry(geometry_type="GEOMETRY", srid=4326, spatial_index=True),
    "postgresql",
)

JSONPayload = JSON().with_variant(JSONB, "postgresql")


class Base(DeclarativeBase):
    pass


class SceneRow(Base):
    __tablename__ = "scenes"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    source: Mapped[str] = mapped_column(String, nullable=False, index=True)
    payload: Mapped[dict] = mapped_column(JSONPayload, nullable=False)
    geometry: Mapped[bytes | None] = mapped_column(GeometryStorage)
    acquired_at: Mapped[str | None] = mapped_column(String, index=True)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)


class AcquisitionRow(Base):
    __tablename__ = "acquisitions"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    scene_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("scenes.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    payload: Mapped[dict] = mapped_column(JSONPayload, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String, unique=True)
    updated_at: Mapped[str] = mapped_column(String, nullable=False, index=True)


class CompositeRow(Base):
    __tablename__ = "composites"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    payload: Mapped[dict] = mapped_column(JSONPayload, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String, unique=True)
    updated_at: Mapped[str] = mapped_column(String, nullable=False, index=True)


class CompositeSceneRow(Base):
    __tablename__ = "composite_scenes"
    __table_args__ = (
        UniqueConstraint("composite_id", "scene_id"),
        Index("ix_composite_scenes_scene_id", "scene_id"),
    )

    composite_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("composites.id", ondelete="CASCADE"),
        primary_key=True,
    )
    scene_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("scenes.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)


class AnalysisRow(Base):
    __tablename__ = "analyses"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    earlier_scene_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("scenes.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    later_scene_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("scenes.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    index_name: Mapped[str] = mapped_column(String, nullable=False)
    payload: Mapped[dict] = mapped_column(JSONPayload, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String, unique=True)
    updated_at: Mapped[str] = mapped_column(String, nullable=False, index=True)

"""Database tables. The migration in alembic/versions creates the same schema."""

import uuid
from datetime import date, datetime

from geoalchemy2 import Geometry
from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Text, UniqueConstraint, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    type_annotation_map = {str: Text, datetime: DateTime(timezone=True)}


class RowMixin:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


def owner_column():
    return mapped_column(ForeignKey("profiles.user_id", ondelete="CASCADE"), index=True)


def aoi_column():
    return mapped_column(ForeignKey("aois.id", ondelete="CASCADE"), index=True)


class Profile(Base):
    __tablename__ = "profiles"
    __table_args__ = (CheckConstraint("role in ('user','admin')", name="profiles_role_check"),)

    # Same id as auth.users on Supabase. The migration adds that foreign key when the table exists.
    user_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    role: Mapped[str] = mapped_column(server_default="user")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Aoi(RowMixin, Base):
    __tablename__ = "aois"
    __table_args__ = (Index("idx_aois_geom", "geom", postgresql_using="gist"),)

    owner_id: Mapped[uuid.UUID] = owner_column()
    name: Mapped[str]
    geom = mapped_column(Geometry("POLYGON", srid=4326, spatial_index=False), nullable=False)
    area_km2: Mapped[float]
    date_from: Mapped[date]
    date_to: Mapped[date]


class Scene(RowMixin, Base):
    __tablename__ = "scenes"

    stac_id: Mapped[str] = mapped_column(unique=True)
    acquired_at: Mapped[date]
    cloud_cover: Mapped[float]
    mgrs_tile: Mapped[str]


class Observation(RowMixin, Base):
    """Index means for one AOI on one scene.

    When too few pixels were usable the means are NULL. The row is still kept, so a
    refresh does not download the same cloudy scene again and the UI can say why it is missing.
    """

    __tablename__ = "observations"
    __table_args__ = (
        UniqueConstraint("aoi_id", "scene_id", name="observations_aoi_scene_key"),
        Index("idx_observations_aoi_date", "aoi_id", "acquired_at"),
    )

    aoi_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("aois.id", ondelete="CASCADE"))
    scene_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("scenes.id", ondelete="CASCADE"))
    acquired_at: Mapped[date] = mapped_column(Date)
    ndvi_mean: Mapped[float | None]
    ndwi_mean: Mapped[float | None]
    ndbi_mean: Mapped[float | None]
    valid_fraction: Mapped[float]
    n_pixels: Mapped[int]


class Job(RowMixin, Base):
    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint("status in ('queued','running','done','failed')", name="jobs_status_check"),
        Index("idx_jobs_status_created", "status", "created_at"),
    )

    aoi_id: Mapped[uuid.UUID] = aoi_column()
    owner_id: Mapped[uuid.UUID] = owner_column()
    status: Mapped[str] = mapped_column(server_default="queued")
    progress: Mapped[int] = mapped_column(server_default="0")
    message: Mapped[str] = mapped_column(server_default="Waiting to start")
    error: Mapped[str | None]
    attempts: Mapped[int] = mapped_column(server_default="0")
    heartbeat_at: Mapped[datetime | None]
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]


class Alert(RowMixin, Base):
    __tablename__ = "alerts"

    aoi_id: Mapped[uuid.UUID] = aoi_column()
    observation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("observations.id", ondelete="CASCADE"))
    index_name: Mapped[str]
    z_score: Mapped[float]
    direction: Mapped[str]
    acquired_at: Mapped[date]


class ApiKey(RowMixin, Base):
    __tablename__ = "api_keys"

    owner_id: Mapped[uuid.UUID] = owner_column()
    name: Mapped[str]
    key_hash: Mapped[str] = mapped_column(unique=True)
    prefix: Mapped[str]
    revoked_at: Mapped[datetime | None]
    last_used_at: Mapped[datetime | None]

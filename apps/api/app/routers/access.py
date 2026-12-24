"""Ownership checks and row-to-response helpers shared by the routers."""

import uuid

from fastapi import HTTPException
from geoalchemy2.shape import to_shape
from shapely.geometry import mapping
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from app.models import Alert, Aoi, Job, Observation, Scene
from app.schemas import AlertOut, AoiOut, JobOut, ObservationOut, SparkPoint

SPARK_POINTS = 24


def owned_aoi(db: Session, aoi_id: uuid.UUID, owner_id: uuid.UUID) -> Aoi:
    """404 for both "missing" and "someone else's", so ids cannot be probed."""
    aoi = db.scalar(select(Aoi).where(Aoi.id == aoi_id, Aoi.owner_id == owner_id))
    if aoi is None:
        raise HTTPException(404, "Area not found.")
    return aoi


def list_aois(db: Session, owner_id: uuid.UUID) -> list[AoiOut]:
    aois = db.scalars(select(Aoi).where(Aoi.owner_id == owner_id).order_by(Aoi.created_at.desc())).all()
    return describe_aois(db, aois)


def describe_aois(db: Session, aois: list[Aoi]) -> list[AoiOut]:
    """Add the latest job, alert count and recent NDVI with one query each, not one per AOI."""
    ids = [a.id for a in aois]
    jobs = {
        j.aoi_id: j
        for j in db.scalars(
            select(Job)
            .where(Job.aoi_id.in_(ids))
            .ext(distinct_on(Job.aoi_id))
            .order_by(Job.aoi_id, Job.created_at.desc())
        )
    }
    alert_counts = select(Alert.aoi_id, func.count()).where(Alert.aoi_id.in_(ids)).group_by(Alert.aoi_id)
    alerts = {aoi_id: count for aoi_id, count in db.execute(alert_counts)}
    recent: dict[uuid.UUID, list[SparkPoint]] = {i: [] for i in ids}
    for aoi_id, day, value in db.execute(
        select(Observation.aoi_id, Observation.acquired_at, Observation.ndvi_mean)
        .where(Observation.aoi_id.in_(ids), Observation.ndvi_mean.is_not(None))
        .order_by(Observation.acquired_at)
    ):
        recent[aoi_id].append(SparkPoint(date=day, value=value))

    return [
        AoiOut(
            id=a.id,
            name=a.name,
            geometry=mapping(to_shape(a.geom)),
            area_km2=round(a.area_km2, 3),
            date_from=a.date_from,
            date_to=a.date_to,
            created_at=a.created_at,
            latest_job=JobOut.model_validate(jobs[a.id]) if a.id in jobs else None,
            alert_count=alerts.get(a.id, 0),
            ndvi_recent=recent[a.id][-SPARK_POINTS:],
        )
        for a in aois
    ]


def list_observations(db: Session, aoi_id: uuid.UUID) -> list[ObservationOut]:
    rows = db.execute(
        select(Observation, Scene)
        .join(Scene, Scene.id == Observation.scene_id)
        .where(Observation.aoi_id == aoi_id)
        .order_by(Observation.acquired_at, Observation.id)
    )
    return [
        ObservationOut(
            id=o.id,
            date=o.acquired_at,
            stac_id=s.stac_id,
            mgrs_tile=s.mgrs_tile,
            cloud_cover=s.cloud_cover,
            valid_fraction=o.valid_fraction,
            used=o.ndvi_mean is not None,
            ndvi=o.ndvi_mean,
            ndwi=o.ndwi_mean,
            ndbi=o.ndbi_mean,
        )
        for o, s in rows
    ]


def list_alerts(db: Session, aoi_id: uuid.UUID) -> list[AlertOut]:
    rows = db.scalars(select(Alert).where(Alert.aoi_id == aoi_id).order_by(Alert.acquired_at.desc(), Alert.index_name))
    return [
        AlertOut(
            id=a.id,
            observation_id=a.observation_id,
            index=a.index_name,
            z_score=a.z_score,
            direction=a.direction,
            date=a.acquired_at,
        )
        for a in rows
    ]

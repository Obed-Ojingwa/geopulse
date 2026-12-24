"""The ingestion pipeline: search scenes, read each AOI window, store the index means."""

import logging
import uuid
from datetime import timedelta

from geoalchemy2.shape import to_shape
from pystac import Item
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.analytics.timeseries import rebuild_alerts
from app.config import get_settings
from app.db import SessionLocal
from app.geo import raster, stac
from app.models import Aoi, Job, Observation, Scene

log = logging.getLogger("geopulse.ingest")


class JobCancelled(Exception):
    """The AOI, and its job with it, was deleted while we were working."""


def run_ingestion(job_id: uuid.UUID) -> None:
    """Run one job and always leave it as done or failed."""
    with SessionLocal() as db:
        try:
            summary = ingest(db, job_id)
            report(db, job_id, status="done", progress=100, message=summary, finished_at=func.now())
        except JobCancelled:
            log.info("job %s cancelled, its area was deleted", job_id)
        except Exception:
            log.exception("job %s failed", job_id)
            db.rollback()
            db.execute(
                update(Job)
                .where(Job.id == job_id)
                .values(
                    status="failed",
                    message="Stopped",
                    error="Satellite data could not be loaded. Refresh the area to try again.",
                    finished_at=func.now(),
                )
            )
            db.commit()


def report(db: Session, job_id: uuid.UUID, **values) -> None:
    """Save progress. Every report is also the heartbeat that proves the worker is alive."""
    result = db.execute(update(Job).where(Job.id == job_id).values(heartbeat_at=func.now(), **values))
    db.commit()
    if result.rowcount == 0:
        raise JobCancelled


def ingest(db: Session, job_id: uuid.UUID) -> str:
    settings = get_settings()
    job = db.get(Job, job_id)
    aoi = db.get(Aoi, job.aoi_id) if job else None
    if aoi is None:
        raise JobCancelled
    polygon = to_shape(aoi.geom)

    report(db, job_id, progress=2, message="Searching the Sentinel-2 catalogue")
    # Refreshing extends date_to, so cap each search at the same two-year limit.
    start = max(aoi.date_from, aoi.date_to - timedelta(days=settings.max_span_days))
    found = stac.best_per_date(stac.search_scenes(polygon, start, aoi.date_to), polygon)

    # Skipping scenes we already have makes a repeated or resumed job safe and quick.
    seen = set(
        db.scalars(
            select(Scene.stac_id)
            .join(Observation, Observation.scene_id == Scene.id)
            .where(Observation.aoi_id == aoi.id)
        )
    )
    todo = stac.pick_scenes([item for item in found if item.id not in seen], settings.max_scenes_per_job)

    used = cloudy = errors = 0
    for number, item in enumerate(todo, start=1):
        day = f"{item.datetime:%d %b %Y}"
        report(
            db,
            job_id,
            progress=5 + int(90 * (number - 1) / len(todo)),
            message=f"Reading scene {number} of {len(todo)}, {day}",
        )
        try:
            stats = raster.scene_statistics(item, polygon)
        except raster.SceneReadError:
            # One unreadable scene should not lose the others. It is not stored, so a refresh retries it.
            log.warning("scene %s could not be read", item.id, exc_info=True)
            errors += 1
            continue
        save_observation(db, aoi.id, item, stats)
        if stats.usable:
            used += 1
        else:
            cloudy += 1

    if todo and errors == len(todo):
        raise RuntimeError("no scene could be read")

    report(db, job_id, progress=97, message="Checking for unusual change")
    rebuild_alerts(db, aoi.id)
    return summarise(len(todo), used, cloudy, errors, already=len(seen))


def save_observation(db: Session, aoi_id: uuid.UUID, item: Item, stats: raster.SceneStats) -> None:
    scene = insert(Scene).values(
        stac_id=item.id,
        acquired_at=item.datetime.date(),
        cloud_cover=stac.cloud_cover(item),
        mgrs_tile=stac.tile_name(item),
    )
    db.execute(scene.on_conflict_do_nothing(index_elements=["stac_id"]))
    scene_id = db.scalar(select(Scene.id).where(Scene.stac_id == item.id))
    if db.scalar(select(Aoi.id).where(Aoi.id == aoi_id)) is None:
        db.rollback()
        raise JobCancelled
    observation = insert(Observation).values(
        aoi_id=aoi_id,
        scene_id=scene_id,
        acquired_at=item.datetime.date(),
        ndvi_mean=stats.ndvi,
        ndwi_mean=stats.ndwi,
        ndbi_mean=stats.ndbi,
        valid_fraction=stats.valid_fraction,
        n_pixels=stats.n_pixels,
    )
    # The unique (aoi_id, scene_id) constraint is the real guard against duplicates.
    db.execute(observation.on_conflict_do_nothing(constraint="observations_aoi_scene_key"))
    db.commit()


def summarise(total: int, used: int, cloudy: int, errors: int, already: int) -> str:
    if total == 0:
        return "Already up to date" if already else "No scenes under 60% cloud in this period"
    text = f"Measured {used} of {total} scenes"
    if cloudy:
        text += f", {cloudy} too cloudy over this area"
    if errors:
        text += f", {errors} could not be read"
    return text

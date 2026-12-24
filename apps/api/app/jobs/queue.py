"""A small job queue in Postgres.

Jobs are rows, so they survive a restart. FOR UPDATE SKIP LOCKED lets several API instances
share the queue without two of them ever claiming the same job.
"""

import asyncio
import logging
import uuid

from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.jobs.ingest import run_ingestion
from app.models import Job

log = logging.getLogger("geopulse.worker")

POLL_SECONDS = 2
STALE_AFTER = "2 minutes"
MAX_ATTEMPTS = 3


def enqueue(db: Session, aoi_id: uuid.UUID, owner_id: uuid.UUID) -> Job:
    """Queue an ingestion, or return the one already waiting or running for this AOI."""
    active = db.scalar(select(Job).where(Job.aoi_id == aoi_id, Job.status.in_(["queued", "running"])))
    if active:
        return active
    job = Job(aoi_id=aoi_id, owner_id=owner_id)
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def recover_stale_jobs(db: Session) -> None:
    """Requeue jobs whose worker died. Ingestion is idempotent, so repeating one is safe.

    Checked on every poll and not only at startup: after a quick restart the heartbeat is
    still fresh, and a startup-only check would leave that job stuck forever.
    """
    stale = (Job.status == "running", Job.heartbeat_at < func.now() - text(f"interval '{STALE_AFTER}'"))
    # A job that keeps killing the process must not be retried for ever.
    db.execute(
        update(Job)
        .where(*stale, Job.attempts >= MAX_ATTEMPTS)
        .values(status="failed", error="The job was interrupted too many times.", finished_at=func.now())
    )
    db.execute(update(Job).where(*stale).values(status="queued", message="Resuming after an interruption"))
    db.commit()


def claim_next_job(db: Session) -> uuid.UUID | None:
    job = db.scalar(
        select(Job).where(Job.status == "queued").order_by(Job.created_at).limit(1).with_for_update(skip_locked=True)
    )
    if job is None:
        db.rollback()
        return None
    job.status = "running"
    job.attempts += 1
    job.started_at = job.started_at or func.now()
    job.heartbeat_at = func.now()
    job.message = "Starting"
    db.commit()
    return job.id


def work_once() -> bool:
    """Run at most one job. Returns False when the queue is empty."""
    with SessionLocal() as db:
        recover_stale_jobs(db)
        job_id = claim_next_job(db)
    if job_id is None:
        return False
    log.info("job %s started", job_id)
    run_ingestion(job_id)
    log.info("job %s finished", job_id)
    return True


async def worker_loop() -> None:
    """One job at a time, off the event loop so the API stays responsive."""
    while True:
        try:
            worked = await asyncio.to_thread(work_once)
        except Exception:  # e.g. the database is briefly unreachable; keep the loop alive
            log.exception("worker error")
            worked = False
        if not worked:
            await asyncio.sleep(POLL_SECONDS)

import asyncio
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import CurrentUser, get_current_user, require_admin
from app.db import SessionLocal, get_db
from app.models import Job
from app.schemas import JobOut

router = APIRouter(tags=["jobs"])


def load_job(job_id: uuid.UUID, owner_id: uuid.UUID) -> JobOut | None:
    with SessionLocal() as db:
        job = db.scalar(select(Job).where(Job.id == job_id, Job.owner_id == owner_id))
        return JobOut.model_validate(job) if job else None


@router.get("/jobs/{job_id}")
def get_job(job_id: uuid.UUID, user: CurrentUser = Depends(get_current_user)) -> JobOut:
    job = load_job(job_id, user.id)
    if job is None:
        raise HTTPException(404, "Job not found.")
    return job


@router.get("/jobs/{job_id}/events", response_class=StreamingResponse)
async def job_events(job_id: uuid.UUID, user: CurrentUser = Depends(get_current_user)) -> StreamingResponse:
    """Server-Sent Events: one `progress` event whenever the job changes, until it ends."""
    first = await asyncio.to_thread(load_job, job_id, user.id)
    if first is None:
        raise HTTPException(404, "Job not found.")
    return StreamingResponse(
        stream_job(first, user.id),
        media_type="text/event-stream",
        # Tell proxies not to buffer, otherwise events arrive all at once at the end.
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def stream_job(job: JobOut, owner_id: uuid.UUID) -> AsyncIterator[str]:
    """The worker writes progress to Postgres and this reads it back once a second.

    Going through the database means it works even if another instance runs the job.
    """
    yield f"event: progress\ndata: {job.model_dump_json()}\n\n"
    idle = 0
    while job.status not in ("done", "failed"):
        await asyncio.sleep(1)
        latest = await asyncio.to_thread(load_job, job.id, owner_id)
        if latest is None:  # the area was deleted
            return
        if latest != job:
            job, idle = latest, 0
            yield f"event: progress\ndata: {job.model_dump_json()}\n\n"
        elif (idle := idle + 1) % 15 == 0:
            yield ": keep-alive\n\n"  # stops proxies closing a quiet connection


@router.get("/admin/jobs")
def all_jobs(_: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)) -> list[JobOut]:
    """The latest 100 jobs of every user. Administrators only."""
    jobs = db.scalars(select(Job).order_by(Job.created_at.desc()).limit(100))
    return [JobOut.model_validate(j) for j in jobs]

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.brief import write_brief
from app.ai.nlq import NotUnderstood, understand
from app.analytics.timeseries import INDEX_COLUMNS, load_timeseries
from app.auth import CurrentUser, get_current_user
from app.db import get_db
from app.models import Aoi
from app.ratelimit import AI_LIMIT, limiter
from app.routers.access import list_observations, owned_aoi
from app.schemas import AiQueryOut, AiQuestion, BriefOut, TimeseriesOut

router = APIRouter(prefix="/ai", tags=["ai analyst"])


@router.post("/query")
@limiter.limit(AI_LIMIT)
def ask(
    request: Request,
    body: AiQuestion,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AiQueryOut:
    """Turn a question into a query on the caller's own areas and run it."""
    aois = list(db.scalars(select(Aoi).where(Aoi.owner_id == user.id).order_by(Aoi.created_at.desc())))
    db.rollback()  # give the connection back while we wait for the model
    try:
        query, aoi, source = understand(body.question, aois, body.current_aoi_id, date.today())
    except NotUnderstood:
        return AiQueryOut(
            understood=False,
            source="rules",
            message="I couldn't understand that. Try naming vegetation, water or built-up land, "
            'for example "show vegetation since March".',
        )
    points = load_timeseries(db, aoi.id, query.index, query.date_from, query.date_to)
    count = f"{len(points)} observation{'' if len(points) == 1 else 's'}"
    period = f"{query.date_from:%d %b %Y} to {query.date_to:%d %b %Y}"
    return AiQueryOut(
        understood=True,
        source=source,
        aoi_name=aoi.name,
        message=f"{query.index.upper()} for {aoi.name}, {period}: {count}.",
        query=query,
        timeseries=TimeseriesOut(aoi_id=aoi.id, index=query.index, points=points),
    )


@router.post("/brief/{aoi_id}")
@limiter.limit(AI_LIMIT)
def brief(
    request: Request,
    aoi_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BriefOut:
    """A short report where every sentence lists the observations it came from."""
    owned_aoi(db, aoi_id, user.id)
    observations = list_observations(db, aoi_id)
    if not any(o.used for o in observations):
        raise HTTPException(409, "There are no clear observations to describe yet.")
    series = {name: load_timeseries(db, aoi_id, name) for name in INDEX_COLUMNS}
    db.rollback()  # give the connection back while we wait for the model
    return write_brief(observations, series)

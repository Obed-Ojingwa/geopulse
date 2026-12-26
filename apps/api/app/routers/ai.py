import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from geoalchemy2.shape import to_shape
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.brief import write_brief
from app.ai.nlq import CAPABILITIES_MESSAGE, UNSUPPORTED_MESSAGE, NotUnderstood, understand
from app.analytics.timeseries import INDEX_COLUMNS, load_timeseries
from app.auth import CurrentUser, get_current_user
from app.db import get_db
from app.geo.boundaries import nigeria_states_at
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
        result = understand(body.question, aois, body.current_aoi_id, date.today())
    except NotUnderstood:
        return AiQueryOut(
            understood=False,
            source="rules",
            intent="unsupported",
            message=UNSUPPORTED_MESSAGE,
        )
    if result.intent == "coordinates":
        centroid = to_shape(result.aoi.geom).centroid
        latitude, longitude = centroid.y, centroid.x
        lat_direction = "N" if latitude >= 0 else "S"
        lon_direction = "E" if longitude >= 0 else "W"
        message = (
            f"The centroid of {result.aoi.name} is approximately "
            f"{abs(latitude):.5f}° {lat_direction}, {abs(longitude):.5f}° {lon_direction} "
            "(WGS 84; latitude, longitude)."
        )
        return AiQueryOut(
            understood=True,
            source=result.source,
            intent=result.intent,
            aoi_name=result.aoi.name,
            message=message,
        )
    if result.intent == "location":
        centroid = to_shape(result.aoi.geom).centroid
        states = nigeria_states_at(centroid.x, centroid.y)
        if len(states) == 1:
            message = (
                f"The centroid of {result.aoi.name} is in {states[0]}, Nigeria. "
                "This is based on 2022 administrative boundaries (geoBoundaries/GRID3, CC BY 4.0)."
            )
        elif states:
            message = (
                f"The centroid of {result.aoi.name} falls on the boundary of "
                f"{', '.join(states)}, Nigeria, so I can't select just one state. "
                "Source: geoBoundaries/GRID3, 2022 (CC BY 4.0)."
            )
        else:
            message = (
                f"I couldn't match the centroid of {result.aoi.name} to a Nigerian state. "
                "The offline state lookup covers Nigeria only; it does not identify the nearest state across borders."
            )
        return AiQueryOut(
            understood=True,
            source=result.source,
            intent=result.intent,
            aoi_name=result.aoi.name,
            message=message,
        )
    if result.intent == "capabilities":
        return AiQueryOut(
            understood=True,
            source=result.source,
            intent=result.intent,
            aoi_name=result.aoi.name,
            message=CAPABILITIES_MESSAGE,
        )
    if result.intent == "unsupported":
        return AiQueryOut(
            understood=False,
            source=result.source,
            intent=result.intent,
            aoi_name=result.aoi.name,
            message=UNSUPPORTED_MESSAGE,
        )

    query = result.query
    if query is None:
        raise RuntimeError("Time-series intent did not include a validated query.")
    points = load_timeseries(db, result.aoi.id, query.index, query.date_from, query.date_to)
    count = f"{len(points)} observation{'' if len(points) == 1 else 's'}"
    period = f"{query.date_from:%d %b %Y} to {query.date_to:%d %b %Y}"
    return AiQueryOut(
        understood=True,
        source=result.source,
        intent=result.intent,
        aoi_name=result.aoi.name,
        message=f"{query.index.upper()} for {result.aoi.name}, {period}: {count}.",
        query=query,
        timeseries=TimeseriesOut(aoi_id=result.aoi.id, index=query.index, points=points),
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

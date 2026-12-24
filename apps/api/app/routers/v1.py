"""Customer delivery API: read-only, API key, rate limited."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.analytics.timeseries import load_timeseries
from app.auth import get_api_key_owner
from app.db import get_db
from app.ratelimit import V1_LIMIT, limiter
from app.routers.access import list_alerts, list_aois, owned_aoi
from app.schemas import AlertOut, AoiOut, IndexName, TimeseriesOut

router = APIRouter(prefix="/v1", tags=["customer api v1"])


@router.get("/aois")
@limiter.limit(V1_LIMIT)
def aois(
    request: Request, owner_id: uuid.UUID = Depends(get_api_key_owner), db: Session = Depends(get_db)
) -> list[AoiOut]:
    return list_aois(db, owner_id)


@router.get("/aois/{aoi_id}/timeseries")
@limiter.limit(V1_LIMIT)
def timeseries(
    request: Request,
    aoi_id: uuid.UUID,
    index: IndexName = "ndvi",
    date_from: date | None = Query(None, alias="from"),
    date_to: date | None = Query(None, alias="to"),
    owner_id: uuid.UUID = Depends(get_api_key_owner),
    db: Session = Depends(get_db),
) -> TimeseriesOut:
    owned_aoi(db, aoi_id, owner_id)
    return TimeseriesOut(aoi_id=aoi_id, index=index, points=load_timeseries(db, aoi_id, index, date_from, date_to))


@router.get("/aois/{aoi_id}/alerts")
@limiter.limit(V1_LIMIT)
def alerts(
    request: Request,
    aoi_id: uuid.UUID,
    owner_id: uuid.UUID = Depends(get_api_key_owner),
    db: Session = Depends(get_db),
) -> list[AlertOut]:
    owned_aoi(db, aoi_id, owner_id)
    return list_alerts(db, aoi_id)

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.analytics.timeseries import load_timeseries
from app.auth import CurrentUser, get_current_user
from app.db import get_db
from app.routers.access import list_alerts, list_observations, owned_aoi
from app.schemas import AlertOut, IndexName, ObservationOut, TimeseriesOut

router = APIRouter(prefix="/aois/{aoi_id}", tags=["measurements"])


@router.get("/timeseries")
def timeseries(
    aoi_id: uuid.UUID,
    index: IndexName = "ndvi",
    date_from: date | None = Query(None, alias="from"),
    date_to: date | None = Query(None, alias="to"),
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TimeseriesOut:
    owned_aoi(db, aoi_id, user.id)
    return TimeseriesOut(aoi_id=aoi_id, index=index, points=load_timeseries(db, aoi_id, index, date_from, date_to))


@router.get("/observations")
def observations(
    aoi_id: uuid.UUID, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[ObservationOut]:
    """Every scene we read, including the ones rejected for cloud."""
    owned_aoi(db, aoi_id, user.id)
    return list_observations(db, aoi_id)


@router.get("/alerts")
def alerts(
    aoi_id: uuid.UUID, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[AlertOut]:
    owned_aoi(db, aoi_id, user.id)
    return list_alerts(db, aoi_id)

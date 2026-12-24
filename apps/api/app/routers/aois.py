import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from geoalchemy2.shape import from_shape
from sqlalchemy.orm import Session

from app.auth import CurrentUser, get_current_user
from app.db import get_db
from app.geo.validate import AoiError, validate_aoi
from app.jobs.queue import enqueue
from app.models import Aoi
from app.ratelimit import CREATE_LIMIT, limiter
from app.routers.access import describe_aois, list_aois, owned_aoi
from app.schemas import AoiCreate, AoiCreated, AoiOut, JobOut

router = APIRouter(prefix="/aois", tags=["areas"])


@router.post("", status_code=201)
@limiter.limit(CREATE_LIMIT)
def create_aoi(
    request: Request,
    body: AoiCreate,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AoiCreated:
    """Store an area and queue the first ingestion."""
    try:
        polygon, area = validate_aoi(body.geometry, body.date_from, body.date_to)
    except AoiError as exc:
        raise HTTPException(422, str(exc)) from exc
    aoi = Aoi(
        owner_id=user.id,
        name=body.name,
        geom=from_shape(polygon, srid=4326),
        area_km2=area,
        date_from=body.date_from,
        date_to=body.date_to,
    )
    db.add(aoi)
    db.commit()
    job = enqueue(db, aoi.id, user.id)
    db.refresh(aoi)
    return AoiCreated(aoi=describe_aois(db, [aoi])[0], job=JobOut.model_validate(job))


@router.get("")
def get_aois(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)) -> list[AoiOut]:
    return list_aois(db, user.id)


@router.get("/{aoi_id}")
def get_aoi(aoi_id: uuid.UUID, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)) -> AoiOut:
    return describe_aois(db, [owned_aoi(db, aoi_id, user.id)])[0]


@router.delete("/{aoi_id}", status_code=204)
def delete_aoi(aoi_id: uuid.UUID, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)) -> None:
    """Deletes the area with its observations, alerts and jobs. A running job notices and stops."""
    db.delete(owned_aoi(db, aoi_id, user.id))
    db.commit()


@router.post("/{aoi_id}/refresh", status_code=202)
@limiter.limit(CREATE_LIMIT)
def refresh_aoi(
    request: Request,
    aoi_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobOut:
    """Extend the period to today and fetch scenes we do not have yet."""
    aoi = owned_aoi(db, aoi_id, user.id)
    aoi.date_to = date.today()
    db.commit()
    return JobOut.model_validate(enqueue(db, aoi.id, user.id))

"""Time-series queries shared by the dashboard, the customer API and the AI features."""

import uuid
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.analytics.alerts import assess
from app.models import Alert, Observation
from app.schemas import IndexName, TimeseriesPoint

INDEX_COLUMNS = {
    "ndvi": Observation.ndvi_mean,
    "ndwi": Observation.ndwi_mean,
    "ndbi": Observation.ndbi_mean,
}


def load_timeseries(
    db: Session,
    aoi_id: uuid.UUID,
    index: IndexName,
    date_from: date | None = None,
    date_to: date | None = None,
) -> list[TimeseriesPoint]:
    column = INDEX_COLUMNS[index]
    rows = db.execute(
        select(Observation.id, Observation.acquired_at, column.label("value"), Observation.valid_fraction)
        .where(Observation.aoi_id == aoi_id, column.is_not(None))
        .order_by(Observation.acquired_at, Observation.id)
    ).all()

    # Assess against the full history first and filter by date afterwards. Otherwise the same
    # observation could be "normal" or "unusual" depending on the range someone asked for.
    points = []
    for row, result in zip(rows, assess([(r.acquired_at, r.value) for r in rows]), strict=True):
        if (date_from and row.acquired_at < date_from) or (date_to and row.acquired_at > date_to):
            continue
        points.append(
            TimeseriesPoint(
                observation_id=row.id,
                date=row.acquired_at,
                value=row.value,
                valid_fraction=row.valid_fraction,
                baseline_median=result.median if result else None,
                expected_low=result.low if result else None,
                expected_high=result.high if result else None,
                z_score=result.z_score if result else None,
                baseline=result.baseline if result else None,
                is_alert=bool(result and result.is_alert),
            )
        )
    return points


def rebuild_alerts(db: Session, aoi_id: uuid.UUID) -> int:
    """Recalculate all alerts for an AOI. New scenes shift the baseline, so old alerts can change."""
    db.execute(delete(Alert).where(Alert.aoi_id == aoi_id))
    count = 0
    for index in INDEX_COLUMNS:
        for point in load_timeseries(db, aoi_id, index):
            if point.is_alert:
                count += 1
                db.add(
                    Alert(
                        aoi_id=aoi_id,
                        observation_id=point.observation_id,
                        index_name=index,
                        z_score=point.z_score,
                        direction="increase" if point.z_score > 0 else "decrease",
                        acquired_at=point.date,
                    )
                )
    db.commit()
    return count

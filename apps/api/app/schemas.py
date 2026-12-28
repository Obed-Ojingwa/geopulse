"""Request and response models. FastAPI builds the /docs page from these."""

import uuid
from datetime import date as Date
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

IndexName = Literal["ndvi", "ndwi", "ndbi"]
JobStatus = Literal["queued", "running", "done", "failed"]
AiIntent = Literal["timeseries", "coordinates", "location", "distance", "capabilities", "unsupported"]


class FromRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)


def clean_name(value: str) -> str:
    value = " ".join(value.split())
    if not value:
        raise ValueError("must not be empty")
    return value


# --- areas of interest and jobs ---


class AoiCreate(BaseModel):
    name: str = Field(max_length=80, examples=["Ikeja, Lagos farmland"])
    geometry: dict[str, Any] = Field(
        description="GeoJSON Polygon, longitude/latitude (EPSG:4326)",
        examples=[
            {
                "type": "Polygon",
                "coordinates": [[[3.345, 6.596], [3.357, 6.596], [3.357, 6.608], [3.345, 6.608], [3.345, 6.596]]],
            }
        ],
    )
    date_from: Date
    date_to: Date

    _clean = field_validator("name")(clean_name)


class JobOut(FromRow):
    id: uuid.UUID
    aoi_id: uuid.UUID
    status: JobStatus
    progress: int
    message: str
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class SparkPoint(BaseModel):
    date: Date
    value: float


class AoiOut(BaseModel):
    id: uuid.UUID
    name: str
    geometry: dict[str, Any]
    area_km2: float
    date_from: Date
    date_to: Date
    created_at: datetime
    latest_job: JobOut | None = None
    alert_count: int = 0
    ndvi_recent: list[SparkPoint] = []


class AoiCreated(BaseModel):
    aoi: AoiOut
    job: JobOut


# --- measurements ---


class TimeseriesPoint(BaseModel):
    observation_id: uuid.UUID
    date: Date
    value: float
    valid_fraction: float = Field(description="Share of AOI pixels that were usable (0 to 1)")
    baseline_median: float | None
    expected_low: float | None = Field(description="Values below this are flagged as unusual")
    expected_high: float | None = Field(description="Values above this are flagged as unusual")
    z_score: float | None
    baseline: Literal["seasonal", "history"] | None
    is_alert: bool


class TimeseriesOut(BaseModel):
    aoi_id: uuid.UUID
    index: IndexName
    points: list[TimeseriesPoint]
    attribution: str = "Contains modified Copernicus Sentinel data"


class ObservationOut(BaseModel):
    id: uuid.UUID
    date: Date
    stac_id: str
    mgrs_tile: str
    cloud_cover: float
    valid_fraction: float
    used: bool = Field(description="False when too few pixels were usable to trust the mean")
    ndvi: float | None
    ndwi: float | None
    ndbi: float | None


class AlertOut(BaseModel):
    id: uuid.UUID
    observation_id: uuid.UUID
    index: IndexName
    z_score: float
    direction: Literal["increase", "decrease"]
    date: Date


# --- API keys ---


class KeyCreate(BaseModel):
    name: str = Field(max_length=60, examples=["Reporting script"])

    _clean = field_validator("name")(clean_name)


class KeyOut(FromRow):
    id: uuid.UUID
    name: str
    prefix: str
    created_at: datetime
    revoked_at: datetime | None
    last_used_at: datetime | None


class KeyCreated(KeyOut):
    key: str = Field(description="Shown once. Only its hash is stored.")


# --- AI ---


class AiQuestion(BaseModel):
    question: str = Field(min_length=3, max_length=300)
    current_aoi_id: uuid.UUID | None = Field(None, description="The area open in the dashboard, if any")


class StructuredQuery(BaseModel):
    """The only thing the language model may produce for a question."""

    aoi_id: uuid.UUID
    index: IndexName
    date_from: Date
    date_to: Date


class AiQueryOut(BaseModel):
    understood: bool
    message: str
    source: Literal["gemini", "rules"]
    intent: AiIntent = "timeseries"
    aoi_name: str | None = None
    query: StructuredQuery | None = None
    timeseries: TimeseriesOut | None = None


class BriefSentence(BaseModel):
    text: str
    observation_ids: list[uuid.UUID]


class BriefOut(BaseModel):
    source: Literal["gemini", "template"]
    note: str | None = None
    sentences: list[BriefSentence]


# --- account ---


class MeOut(BaseModel):
    user_id: uuid.UUID
    email: str | None
    role: Literal["user", "admin"]


class DevLogin(BaseModel):
    email: str = Field(max_length=200, pattern=r"^[^@\s]+@[^@\s]+$")

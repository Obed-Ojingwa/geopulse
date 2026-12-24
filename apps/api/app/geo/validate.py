"""AOI validation. Areas are always measured in metres (UTM), never in degrees."""

from datetime import date
from math import floor

from pyproj import Transformer
from shapely import force_2d, transform
from shapely.errors import GEOSException
from shapely.geometry import Polygon, shape
from shapely.validation import explain_validity

from app.config import get_settings

MAX_VERTICES = 500
SENTINEL2_L2A_START = date(2017, 1, 1)


class AoiError(ValueError):
    """The AOI is not acceptable. The message is safe to show to the user."""


def utm_epsg(lon: float, lat: float) -> int:
    """EPSG code of the UTM zone containing a point. Zones are 6 degrees wide."""
    zone = min(floor((lon + 180) / 6) + 1, 60)
    return (32600 if lat >= 0 else 32700) + zone


def area_km2(polygon: Polygon) -> float:
    """Reproject to the local UTM zone so the area is in real square metres."""
    epsg = utm_epsg(polygon.centroid.x, polygon.centroid.y)
    to_utm = Transformer.from_crs("EPSG:4326", f"EPSG:{epsg}", always_xy=True)
    projected = transform(polygon, to_utm.transform, interleaved=False)
    return projected.area / 1_000_000


def parse_polygon(geojson: dict) -> Polygon:
    """Turn a GeoJSON Polygon into a clean shapely polygon or raise AoiError."""
    if geojson.get("type") != "Polygon":
        raise AoiError("The area must be a GeoJSON Polygon.")
    try:
        polygon = force_2d(shape(geojson))
    except (GEOSException, ValueError, TypeError, IndexError, KeyError, AttributeError) as exc:
        raise AoiError("The polygon coordinates could not be read.") from exc

    if polygon.is_empty:
        raise AoiError("The polygon is empty.")
    if len(polygon.exterior.coords) > MAX_VERTICES:
        raise AoiError(f"The polygon has too many points. The limit is {MAX_VERTICES}.")
    west, south, east, north = polygon.bounds
    # Written as "not inside" so NaN and infinity are rejected too.
    if not (-180 <= west <= east <= 180 and -90 <= south <= north <= 90):
        raise AoiError("Coordinates must be longitude, latitude in degrees (EPSG:4326).")
    if not polygon.is_valid:
        raise AoiError(f"The polygon is not valid: {explain_validity(polygon)}.")
    return polygon


def validate_aoi(geojson: dict, date_from: date, date_to: date) -> tuple[Polygon, float]:
    """Check geometry, size and dates. Returns the polygon and its area in km2."""
    settings = get_settings()
    polygon = parse_polygon(geojson)

    area = area_km2(polygon)
    if area > settings.max_aoi_km2:
        raise AoiError(f"The area is {area:.1f} km². The limit is {settings.max_aoi_km2:g} km².")
    if area < 0.01:
        raise AoiError("The area is too small. Draw at least 0.01 km² (about 100 satellite pixels).")

    if date_from >= date_to:
        raise AoiError("The start date must be before the end date.")
    if date_to > date.today():
        raise AoiError("The end date cannot be in the future.")
    if date_from < SENTINEL2_L2A_START:
        raise AoiError("Sentinel-2 data is available from 2017 onwards.")
    if (date_to - date_from).days > settings.max_span_days:
        raise AoiError("The date range is too long. The limit is 2 years.")
    return polygon, area

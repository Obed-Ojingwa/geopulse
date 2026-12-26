"""Offline lookup for Nigeria's first-level administrative boundaries."""

import json
from functools import lru_cache
from pathlib import Path

from shapely.geometry import Point, shape
from shapely.geometry.base import BaseGeometry

DATA_PATH = Path(__file__).parent / "data" / "nigeria_adm1.geojson"


@lru_cache(maxsize=1)
def _nigeria_boundaries() -> tuple[tuple[str, BaseGeometry], ...]:
    with DATA_PATH.open(encoding="utf-8") as source:
        collection = json.load(source)
    return tuple(
        (feature["properties"]["shapeName"], shape(feature["geometry"]))
        for feature in collection["features"]
    )


def nigeria_states_at(longitude: float, latitude: float) -> list[str]:
    """Return Nigeria's administrative areas covering a WGS 84 point."""
    point = Point(longitude, latitude)
    return sorted(name for name, boundary in _nigeria_boundaries() if boundary.covers(point))

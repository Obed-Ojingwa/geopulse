from datetime import date, timedelta

import pytest
from shapely.geometry import box, mapping

from app.geo.validate import AoiError, area_km2, parse_polygon, utm_epsg, validate_aoi

START, END = date(2025, 1, 1), date(2025, 12, 31)


def test_self_intersecting_polygon_is_rejected():
    bowtie = {"type": "Polygon", "coordinates": [[[3, 6], [3.01, 6.01], [3.01, 6], [3, 6.01], [3, 6]]]}
    with pytest.raises(AoiError, match="not valid"):
        parse_polygon(bowtie)


@pytest.mark.parametrize(
    "geometry",
    [
        {"type": "Point", "coordinates": [3, 6]},
        {"type": "Polygon", "coordinates": []},
        {"type": "Polygon", "coordinates": "nonsense"},
        {"type": "Polygon"},
        {"type": "Polygon", "coordinates": [[[500, 6], [501, 6], [501, 7], [500, 6]]]},
        {"type": "Polygon", "coordinates": [[[float("nan"), 6], [3, 7], [4, 7], [float("nan"), 6]]]},
    ],
)
def test_bad_geometry_gives_a_clear_error(geometry):
    with pytest.raises(AoiError):
        parse_polygon(geometry)


def test_utm_zones():
    assert utm_epsg(3.7, 6.9) == 32631  # Ode-Remo
    assert utm_epsg(8.5, 7.7) == 32632  # Makurdi
    assert utm_epsg(151.2, -33.9) == 32756  # Sydney, southern hemisphere


def test_area_is_measured_in_metres():
    # On the WGS84 ellipsoid at 6.9 N, 0.01 degrees is 1105.9 m north-south and 1105.3 m east-west.
    assert area_km2(box(3.70, 6.895, 3.71, 6.905)) == pytest.approx(1.1059 * 1.1053, rel=0.002)


def test_limits():
    with pytest.raises(AoiError, match="limit is 25 km²"):
        validate_aoi(mapping(box(3.6, 6.9, 3.7, 7.0)), START, END)
    small = mapping(box(3.66, 6.94, 3.67, 6.95))
    with pytest.raises(AoiError, match="2 years"):
        validate_aoi(small, date(2022, 1, 1), date(2025, 1, 1))
    with pytest.raises(AoiError, match="before"):
        validate_aoi(small, END, START)
    with pytest.raises(AoiError, match="future"):
        validate_aoi(small, date.today(), date.today() + timedelta(days=2))

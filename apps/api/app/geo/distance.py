"""Geodesic distance calculations for WGS 84 coordinates."""

from pyproj import Geod

WGS84 = Geod(ellps="WGS84")


def geodesic_distance_km(
    start_longitude: float,
    start_latitude: float,
    end_longitude: float,
    end_latitude: float,
) -> float:
    """Return shortest surface distance between two WGS 84 coordinates in kilometres."""
    _, _, metres = WGS84.inv(start_longitude, start_latitude, end_longitude, end_latitude)
    return abs(metres) / 1000

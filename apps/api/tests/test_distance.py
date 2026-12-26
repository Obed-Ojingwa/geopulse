import pytest

from app.geo.distance import geodesic_distance_km


def test_geodesic_distance_is_in_surface_kilometres():
    assert geodesic_distance_km(0, 0, 1, 0) == pytest.approx(111.319, abs=0.01)
    assert geodesic_distance_km(3.4, 6.5, 3.4, 6.5) == 0

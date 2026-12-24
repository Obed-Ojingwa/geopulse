import numpy as np
import pytest
from pystac import Asset

from app.geo.indices import nan_mean, ndbi, ndvi, ndwi
from app.geo.raster import reflectance_scale, to_reflectance


def test_known_values():
    green, red, nir, swir = (np.array([v]) for v in (0.08, 0.05, 0.45, 0.20))
    assert ndvi(nir, red)[0] == pytest.approx(0.8)
    assert ndwi(green, nir)[0] == pytest.approx((0.08 - 0.45) / 0.53)
    assert ndbi(swir, nir)[0] == pytest.approx((0.20 - 0.45) / 0.65)


def test_zero_division_and_nan_become_nan():
    result = ndvi(np.array([0.0, np.nan, 0.4]), np.array([0.0, 0.1, 0.1]))
    assert np.isnan(result[0]) and np.isnan(result[1])
    assert nan_mean(result) == pytest.approx(0.6)
    assert nan_mean(np.array([np.nan])) is None


def test_slightly_negative_reflectance_stays_in_range():
    # Without clipping this would be 0.021 / -0.019, far outside [-1, 1]
    assert -1 <= ndvi(np.array([0.001]), np.array([-0.02]))[0] <= 1


def test_listed_offset_must_not_be_subtracted_again():
    """Earth Search metadata lists offset -0.1, but its files already have the offset removed."""
    asset = Asset("x.tif", extra_fields={"raster:bands": [{"scale": 0.0001, "offset": -0.1}]})
    scale = reflectance_scale(asset)
    red, nir = np.array([500]), np.array([4500])  # reflectance 0.05 and 0.45

    def measure(red_dn, nir_dn, offset):
        r, n = (to_reflectance(dn, scale, offset) for dn in (red_dn, nir_dn))
        return ((n - r) / (n + r))[0]  # the raw formula, without our clipping, to show the damage

    assert measure(red, nir, 0) == pytest.approx(0.8, abs=1e-4)
    assert measure(red, nir, -0.1) > 1  # subtracting twice is not even physically possible
    # An original ESA file (1000 still added) needs the offset, and is badly biased without it.
    assert measure(red + 1000, nir + 1000, -0.1) == pytest.approx(0.8, abs=1e-4)
    assert measure(red + 1000, nir + 1000, 0) == pytest.approx(0.571, abs=1e-3)


def test_zero_is_no_data():
    assert np.isnan(to_reflectance(np.array([0]), 0.0001)[0])

"""Spectral indices as pure functions on reflectance arrays."""

import numpy as np


def normalised_difference(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """(a - b) / (a + b), or NaN where the result would be meaningless.

    After the reflectance offset, very dark pixels can go slightly negative. Then a + b can
    approach zero and the ratio explodes outside [-1, 1], so negative inputs are clipped to 0.
    """
    a = np.where(np.isnan(a), np.nan, np.maximum(a, 0))
    b = np.where(np.isnan(b), np.nan, np.maximum(b, 0))
    total = a + b
    out = np.full(total.shape, np.nan, dtype="float64")
    np.divide(a - b, total, out=out, where=total > 0)
    return out


def ndvi(nir, red):
    """Vegetation: healthy leaves reflect near-infrared strongly and absorb red."""
    return normalised_difference(nir, red)


def ndwi(green, nir):
    """Open water (McFeeters): water reflects green and absorbs near-infrared."""
    return normalised_difference(green, nir)


def ndbi(swir1, nir):
    """Built-up or bare ground: reflects shortwave-infrared more than near-infrared."""
    return normalised_difference(swir1, nir)


def nan_mean(values: np.ndarray) -> float | None:
    """Mean of the valid pixels, or None when there are none."""
    return float(np.nanmean(values)) if np.isfinite(values).any() else None

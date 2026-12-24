"""Windowed reads from Cloud-Optimized GeoTIFFs, the core of the project.

A full Sentinel-2 band is about 110 x 110 km and hundreds of MB. A COG is tiled internally,
so with HTTP range requests we fetch only the tiles under the AOI.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from math import ceil, floor

import numpy as np
import rasterio
from pystac import Asset, Item
from rasterio.enums import Resampling
from rasterio.features import geometry_mask
from rasterio.transform import from_origin
from rasterio.warp import transform_geom
from rasterio.windows import from_bounds
from shapely.geometry import Polygon, mapping, shape

from app.geo.indices import nan_mean, ndbi, ndvi, ndwi

BANDS = ("green", "red", "nir", "swir16")
PIXEL = 10  # metres: the native size of green, red and nir. swir16 and scl are 20 m.
MIN_VALID_FRACTION = 0.3

# Scene classification (SCL) classes that must not be measured:
# 0 no data, 1 saturated, 3 cloud shadow, 8 and 9 cloud, 10 thin cirrus
BAD_SCL = (0, 1, 3, 8, 9, 10)

GDAL_OPTIONS = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",  # do not probe the bucket for sidecar files
    "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
    "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES",  # fewer round trips
    # Give up when data stops flowing, not after a fixed time: a slow line can still be healthy.
    "GDAL_HTTP_LOW_SPEED_LIMIT": "500",  # bytes per second...
    "GDAL_HTTP_LOW_SPEED_TIME": "30",  # ...for this many seconds
    "GDAL_HTTP_CONNECTTIMEOUT": "20",
    "GDAL_HTTP_MAX_RETRY": "2",
    "GDAL_HTTP_RETRY_DELAY": "1",
    "GDAL_CACHEMAX": 64 * 1024 * 1024,  # bytes, small because the free server has 512 MB of RAM
}


class SceneReadError(Exception):
    """The scene could not be read, usually because of the network."""


@dataclass(frozen=True)
class SceneStats:
    """AOI means for one scene. The means are None when too few pixels were usable."""

    ndvi: float | None
    ndwi: float | None
    ndbi: float | None
    valid_fraction: float
    n_pixels: int  # usable pixels

    @property
    def usable(self) -> bool:
        return self.ndvi is not None


@dataclass(frozen=True)
class Grid:
    """The 10 m pixel grid every band is read onto, in the raster's own CRS."""

    bounds: tuple[float, float, float, float]
    shape: tuple[int, int]
    inside: np.ndarray  # True for pixels inside the AOI polygon
    aoi_pixels: int  # pixels in the whole AOI, including any part outside this tile


def reflectance_scale(asset: Asset) -> float:
    """Factor that turns stored integers into reflectance (0.0001 for Sentinel-2).

    The metadata also lists `offset: -0.1` for processing baseline 04.00 and later (January 2022),
    because ESA adds 1000 to every stored value. We deliberately do NOT apply it: Earth Search
    removed that 1000 when it made these COGs, so applying the listed offset subtracts it twice
    (we measured an impossible NDVI of 1.31 that way).

    The item flag `earthsearch:boa_offset_applied` is meant to say so, but it is unreliable. Scenes
    flagged False had sea pixels far below 1000, which cannot happen if the 1000 were still there.
    scripts/check_offset.py repeats that check against live data.
    """
    band = (asset.extra_fields.get("raster:bands") or [{}])[0]
    return float(band.get("scale", 0.0001))


def to_reflectance(raw: np.ndarray, scale: float, offset: float = 0.0) -> np.ndarray:
    """Stored integers to reflectance. 0 means "no data" in Sentinel-2."""
    values = raw.astype("float32")
    values[raw == 0] = np.nan
    return values * scale + offset


def build_grid(src: rasterio.DatasetReader, aoi: Polygon) -> Grid | None:
    """The part of this tile under the AOI, or None if they do not overlap."""
    # The AOI is in degrees but each tile is in metres in its own UTM zone.
    geom = shape(transform_geom("EPSG:4326", src.crs, mapping(aoi)))

    def snap(west, south, east, north):
        # Snap outwards to 20 m so 10 m and 20 m pixels line up exactly.
        return floor(west / 20) * 20, floor(south / 20) * 20, ceil(east / 20) * 20, ceil(north / 20) * 20

    def mask(bounds):
        west, south, east, north = bounds
        size = (int((north - south) / PIXEL), int((east - west) / PIXEL))
        return ~geometry_mask([mapping(geom)], size, from_origin(west, north, PIXEL, PIXEL))

    full = snap(*geom.bounds)
    tile = src.bounds
    west, south = max(full[0], tile.left), max(full[1], tile.bottom)
    east, north = min(full[2], tile.right), min(full[3], tile.top)
    if west >= east or south >= north:
        return None
    clipped = (west, south, east, north)
    inside = mask(clipped)
    return Grid(clipped, inside.shape, inside, int(mask(full).sum()))


def read_window(src: rasterio.DatasetReader, grid: Grid, resampling: Resampling) -> np.ndarray:
    """Read only the AOI window. out_shape resamples 20 m bands onto the 10 m grid."""
    window = from_bounds(*grid.bounds, transform=src.transform)
    return src.read(1, window=window, out_shape=grid.shape, resampling=resampling)


def scene_statistics(item: Item, aoi: Polygon) -> SceneStats:
    """Mean NDVI, NDWI and NDBI over the clear pixels of an AOI in one scene."""
    try:
        with rasterio.Env(**GDAL_OPTIONS):
            # The cloud mask is tiny. Reading it first means a cloudy scene costs almost nothing.
            with rasterio.open(item.assets["scl"].href) as src:
                grid = build_grid(src, aoi)
                if grid is None or grid.aoi_pixels == 0:
                    return SceneStats(None, None, None, 0.0, 0)
                # Class numbers cannot be averaged, so take the nearest one.
                scl = read_window(src, grid, Resampling.nearest)

        clear = grid.inside & ~np.isin(scl, BAD_SCL)
        n_pixels = int(clear.sum())
        valid_fraction = n_pixels / grid.aoi_pixels
        if valid_fraction < MIN_VALID_FRACTION:
            return SceneStats(None, None, None, valid_fraction, n_pixels)

        def read_band(name: str) -> np.ndarray:
            asset = item.assets[name]
            with rasterio.Env(**GDAL_OPTIONS), rasterio.open(asset.href) as src:
                raw = read_window(src, grid, Resampling.bilinear)
            values = to_reflectance(raw, reflectance_scale(asset))
            values[~clear] = np.nan
            return values

        # Waiting on the network dominates, so the four bands of this one scene load together.
        with ThreadPoolExecutor(len(BANDS)) as pool:
            green, red, nir, swir16 = pool.map(read_band, BANDS)
    except (rasterio.errors.RasterioError, KeyError) as exc:
        raise SceneReadError(f"{item.id}: {exc}") from exc

    return SceneStats(
        ndvi=nan_mean(ndvi(nir, red)),
        ndwi=nan_mean(ndwi(green, nir)),
        ndbi=nan_mean(ndbi(swir16, nir)),
        valid_fraction=valid_fraction,
        n_pixels=n_pixels,
    )

"""Phase 0 proof of concept: one scene window, real NDVI/NDWI/NDBI.

Run:  python scripts/poc.py land | land-unapplied | river

It also answers a question the metadata leaves ambiguous: when a scene says
`earthsearch:boa_offset_applied = true` AND lists `offset: -0.1`, do the pixels
still need the offset? Printing the darkest raw values lets us see for ourselves.
"""

import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import rasterio
from pystac_client import Client
from rasterio.enums import Resampling
from rasterio.features import geometry_mask
from rasterio.warp import transform_geom
from rasterio.windows import from_bounds
from shapely.geometry import box, mapping, shape

GDAL = dict(
    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
    CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
    GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES",
    GDAL_HTTP_LOW_SPEED_LIMIT="500",
    GDAL_HTTP_LOW_SPEED_TIME="30",
)
LAND = box(3.660, 6.940, 3.672, 6.952)  # near Ode-Remo, Ogun State
CASES = {
    "land": (LAND, "2026-12-20", True),
    "land-unapplied": (LAND, "2025-02-13", False),
    "river": (box(8.515, 7.744, 8.527, 7.752), "2025-01-01/2025-02-28", None),  # Benue, Makurdi
}


def main(case: str) -> None:
    aoi, when, _ = CASES[case]
    catalogue = Client.open("https://earth-search.aws.element84.com/v1")
    items = catalogue.search(
        collections=["sentinel-2-l2a"], intersects=mapping(aoi), datetime=when, query={"eo:cloud_cover": {"lt": 60}}
    ).items()
    item = min(items, key=lambda i: i.properties["eo:cloud_cover"])
    started = time.time()

    # The tile footprint is in degrees but its pixels are in UTM metres.
    crs = item.properties["proj:code"]  # pystac upgrades the older proj:epsg field to this
    geom = shape(transform_geom("EPSG:4326", crs, mapping(aoi)))

    def read(name: str) -> np.ndarray:
        with rasterio.Env(**GDAL), rasterio.open(item.assets[name].href) as src:
            window = from_bounds(*bounds, transform=src.transform)
            method = Resampling.nearest if name == "scl" else Resampling.bilinear
            return src.read(1, window=window, out_shape=shape_px, resampling=method)

    x0, y0, x1, y1 = (round(v / 20) * 20 for v in geom.bounds)  # snap to the 20 m grid
    bounds, shape_px = (x0, y0, x1, y1), (int((y1 - y0) / 10), int((x1 - x0) / 10))
    names = ("scl", "green", "red", "nir", "swir16")
    with ThreadPoolExecutor(5) as pool:
        b = dict(zip(names, pool.map(read, names), strict=True))

    inside = ~geometry_mask([mapping(geom)], shape_px, rasterio.transform.from_origin(x0, y1, 10, 10))
    ok = inside & ~np.isin(b["scl"], [0, 1, 3, 8, 9, 10])
    print(
        f"{case}: {item.id} boa_offset_applied={item.properties.get('earthsearch:boa_offset_applied')} "
        f"valid={ok.sum() / inside.sum():.0%} window={shape_px} in {time.time() - started:.0f}s"
    )
    print("  raw DN min/p1/p50:", {n: [int(np.percentile(b[n][ok], p)) for p in (0, 1, 50)] for n in names[1:]})
    for offset in (0.0, -0.1):
        g, r, n, s = (b[k][ok] * 0.0001 + offset for k in names[1:])
        with np.errstate(all="ignore"):
            pairs = {"NDVI": (n, r), "NDWI": (g, n), "NDBI": (s, n)}
            means = "  ".join(f"{k} {np.nanmean((x - y) / (x + y)):+.3f}" for k, (x, y) in pairs.items())
            print(f"  offset {offset:+.1f}: {means}  negative red px {np.mean(r < 0):.0%}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "land")

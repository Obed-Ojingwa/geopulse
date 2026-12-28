"""Is the +1000 storage offset really gone from Earth Search COGs, whatever the metadata says?

Open sea is almost black in near-infrared, so its stored values should be near 0 when the offset
was removed and near 1000 when it was not. We sample scenes flagged as NOT corrected.

Run:  python scripts/check_offset.py      (about a minute, reads small overviews only)
"""

from concurrent.futures import ThreadPoolExecutor

import numpy as np
import rasterio
from pystac_client import Client

COASTS = {
    "Lagos": (3.3515, 6.6018),
    "Venice": (12.4, 45.3),
    "San Francisco": (-122.4, 37.75),
    "Cape Town": (18.4, -33.95),
}
GDAL = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif"}


def unflagged_scenes(coast: str) -> list:
    search = Client.open("https://earth-search.aws.element84.com/v1").search(
        collections=["sentinel-2-l2a"],
        intersects={"type": "Point", "coordinates": COASTS[coast]},
        datetime="2022-02-01/2025-12-20",
        query={"eo:cloud_cover": {"lt": 25}},
        max_items=100,
    )
    return [i for i in search.items() if i.properties.get("earthsearch:boa_offset_applied") is False][:2]


def describe(item) -> str:
    with rasterio.Env(**GDAL), rasterio.open(item.assets["nir"].href) as src:
        values = src.read(1, out_shape=(686, 686))  # a coarse overview of the whole tile
    values = values[values > 0]
    return f"{item.id}: darkest 5% at {np.percentile(values, 5):.0f}, {np.mean(values < 1000):.0%} of pixels below 1000"


if __name__ == "__main__":
    with ThreadPoolExecutor(8) as pool:
        scenes = [item for group in pool.map(unflagged_scenes, COASTS) for item in group]
        for line in pool.map(describe, scenes):
            print(line)

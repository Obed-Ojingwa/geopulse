"""Find Sentinel-2 scenes in the public Earth Search STAC catalogue."""

from collections import defaultdict
from datetime import date

from pystac import Item
from pystac_client import Client
from pystac_client.stac_api_io import StacApiIO
from shapely.geometry import Polygon, mapping, shape

STAC_URL = "https://earth-search.aws.element84.com/v1"
COLLECTION = "sentinel-2-l2a"
MAX_CLOUD_COVER = 60 # Limit cloud cover to 60% because the AOI is small and we can afford to be picky.


def search_scenes(aoi: Polygon, date_from: date, date_to: date) -> list[Item]:
    """All scenes touching the AOI in the date range with less than 60% cloud."""
    client = Client.open(STAC_URL, stac_io=StacApiIO(max_retries=3, timeout=30))
    search = client.search(
        collections=[COLLECTION],
        intersects=mapping(aoi),
        datetime=f"{date_from.isoformat()}/{date_to.isoformat()}",
        query={"eo:cloud_cover": {"lt": MAX_CLOUD_COVER}},
        limit=100,
    )
    return sorted(search.items(), key=lambda item: item.datetime)


def best_per_date(items: list[Item], aoi: Polygon) -> list[Item]:
    """Keep one scene per date.

    Neighbouring tiles overlap and scenes are sometimes reprocessed, so one satellite pass can
    appear several times. Prefer the scene covering most of the AOI, then the newest processing.
    """
    by_date: dict[date, list[Item]] = defaultdict(list)
    for item in items:
        by_date[item.datetime.date()].append(item)

    def rank(item: Item):
        footprint = shape(item.geometry)
        covered = footprint.intersection(aoi).area / aoi.area  # a ratio, so degrees are fine
        return (round(covered, 2), int(item.properties.get("s2:sequence", 0)), item.id)

    return [max(group, key=rank) for _, group in sorted(by_date.items())]


def pick_scenes(items: list[Item], limit: int) -> list[Item]:
    """Choose at most `limit` scenes, spread across the whole period.

    Taking only the clearest scenes would leave nothing from the rainy season. So take the
    clearest scene of every month, then the second clearest of every month, and so on.
    """
    by_month: dict[tuple[int, int], list[Item]] = defaultdict(list)
    for item in items:
        by_month[(item.datetime.year, item.datetime.month)].append(item)
    for group in by_month.values():
        group.sort(key=cloud_cover)

    picked: list[Item] = []
    while len(picked) < min(limit, len(items)):
        round_ = [group.pop(0) for group in by_month.values() if group]
        picked += sorted(round_, key=cloud_cover)[: limit - len(picked)]
    return sorted(picked, key=lambda item: item.datetime)


def cloud_cover(item: Item) -> float:
    return float(item.properties["eo:cloud_cover"])


def tile_name(item: Item) -> str:
    return item.properties.get("grid:code", "").removeprefix("MGRS-")

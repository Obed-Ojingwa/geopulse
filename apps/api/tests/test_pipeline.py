"""The whole ingestion pipeline on tiny GeoTIFFs, with only the catalogue search replaced."""

from datetime import UTC, datetime

import numpy as np
import pytest
import rasterio
from pystac import Asset, Item
from rasterio.transform import from_origin
from rasterio.warp import transform_bounds
from shapely.geometry import box, mapping
from sqlalchemy import text

from app.geo import raster, stac
from app.jobs.queue import work_once

WEST, NORTH, SIZE = 572_000, 768_000, 2400  # metres in UTM 31N, near Ode-Remo


def make_scene(folder, day: str, cloudy=False, name=None) -> Item:
    """Vegetation (NDVI 0.8) on the west half, bare soil (NDVI 0.2) on the east half."""
    name = name or f"S2X_31NEH_{day.replace('-', '')}_0_L2A"
    ground = {"green": (0.08, 0.15), "red": (0.05, 0.20), "nir": (0.45, 0.30), "swir16": (0.20, 0.40)}
    assets = {}
    for band in (*ground, "scl"):
        pixel = 20 if band in ("swir16", "scl") else 10
        n = SIZE // pixel
        if band == "scl":
            data = np.full((n, n), 9 if cloudy else 4, dtype="uint8")
            data[: n // 10] = 9  # a strip of cloud along the north edge
        else:
            data = np.empty((n, n), dtype="uint16")
            data[:, : n // 2], data[:, n // 2 :] = (round(v * 10_000) for v in ground[band])
        path = folder / f"{name}_{band}.tif"
        with rasterio.open(
            path, "w", driver="GTiff", width=n, height=n, count=1, dtype=data.dtype,
            crs="EPSG:32631", transform=from_origin(WEST, NORTH, pixel, pixel), nodata=0,
        ) as dst:  # fmt: skip
            dst.write(data, 1)
        extra = {} if band == "scl" else {"raster:bands": [{"scale": 0.0001, "offset": -0.1}]}
        assets[band] = Asset(str(path), extra_fields=extra)

    footprint = box(*transform_bounds("EPSG:32631", "EPSG:4326", WEST, NORTH - SIZE, WEST + SIZE, NORTH))
    item = Item(
        name, mapping(footprint), list(footprint.bounds), datetime.fromisoformat(day).replace(tzinfo=UTC),
        {"eo:cloud_cover": 12.0, "grid:code": "MGRS-31NEH", "s2:sequence": name.split("_")[-2]},
    )  # fmt: skip
    for key, asset in assets.items():
        item.add_asset(key, asset)
    return item


def lonlat_box(west, south, east, north):
    return box(*transform_bounds("EPSG:32631", "EPSG:4326", west, south, east, north))


def test_window_mask_and_indices(tmp_path):
    item = make_scene(tmp_path, "2025-01-05")
    west_half = lonlat_box(WEST + 200, NORTH - 2000, WEST + 1000, NORTH - 1000)
    stats = raster.scene_statistics(item, west_half)
    assert stats.ndvi == pytest.approx(0.8, abs=0.005)
    assert stats.ndwi == pytest.approx((0.08 - 0.45) / 0.53, abs=0.005)
    assert stats.ndbi == pytest.approx((0.20 - 0.45) / 0.65, abs=0.005)
    assert stats.valid_fraction == 1
    assert stats.n_pixels == pytest.approx(80 * 100, rel=0.03)


def test_area_partly_outside_the_tile_lowers_the_valid_share(tmp_path):
    item = make_scene(tmp_path, "2025-01-05")
    half_out = lonlat_box(WEST - 800, NORTH - 2000, WEST + 800, NORTH - 1000)
    assert raster.scene_statistics(item, half_out).valid_fraction == pytest.approx(0.5, abs=0.02)
    outside = lonlat_box(WEST + 9000, NORTH - 2000, WEST + 9800, NORTH - 1000)
    assert not raster.scene_statistics(item, outside).usable


def test_scene_choice(tmp_path):
    aoi = lonlat_box(WEST + 200, NORTH - 2000, WEST + 1000, NORTH - 1000)
    old = make_scene(tmp_path, "2025-01-05")
    reprocessed = make_scene(tmp_path, "2025-01-05", name="S2X_31NEH_20250105_1_L2A")
    assert stac.best_per_date([old, reprocessed], aoi) == [reprocessed]

    january = [make_scene(tmp_path, f"2025-01-{d:02}") for d in (5, 10, 15)]
    june = make_scene(tmp_path, "2025-06-10")
    june.properties["eo:cloud_cover"] = 55  # the only June scene, and the cloudiest of all
    picked = stac.pick_scenes([*january, june], limit=2)
    assert june in picked and len(picked) == 2


def test_ingestion_end_to_end_and_resume(tmp_path, monkeypatch, client, alice, db):
    db.execute(text("DELETE FROM jobs"))
    db.commit()
    scenes = [make_scene(tmp_path, d, cloudy=d == "2025-03-05") for d in ("2025-01-05", "2025-02-05", "2025-03-05")]
    monkeypatch.setattr(stac, "search_scenes", lambda *_: scenes)
    aoi = lonlat_box(WEST + 200, NORTH - 2000, WEST + 1000, NORTH - 1000)
    body = {"name": "Fixture", "geometry": mapping(aoi), "date_from": "2025-01-01", "date_to": "2025-12-31"}
    created = client.post("/aois", json=body, headers=alice).json()
    aoi_id, job_id = created["aoi"]["id"], created["job"]["id"]

    # Simulate a server killed after the first scene: the job says running, its heartbeat is old.
    real_read, reads = raster.scene_statistics, []

    def dies_on_second(item, polygon):
        reads.append(item.id)
        if len(reads) == 2:
            raise KeyboardInterrupt
        return real_read(item, polygon)

    monkeypatch.setattr(raster, "scene_statistics", dies_on_second)
    with pytest.raises(KeyboardInterrupt):
        work_once()
    assert client.get(f"/jobs/{job_id}", headers=alice).json()["status"] == "running"
    assert work_once() is False  # the heartbeat is fresh, so nobody steals it
    db.execute(text("UPDATE jobs SET heartbeat_at = now() - interval '3 minutes' WHERE id = :id"), {"id": job_id})
    db.commit()

    assert work_once() is True
    job = client.get(f"/jobs/{job_id}", headers=alice).json()
    assert (job["status"], job["progress"]) == ("done", 100)
    assert reads.count(scenes[0].id) == 1  # finished work was not repeated

    rows = client.get(f"/aois/{aoi_id}/observations", headers=alice).json()
    assert [r["used"] for r in rows] == [True, True, False]
    points = client.get(f"/aois/{aoi_id}/timeseries?index=ndvi&from=2025-02-01", headers=alice).json()["points"]
    assert [p["date"] for p in points] == ["2025-02-05"]
    assert points[0]["value"] == pytest.approx(0.8, abs=0.005)

    events = client.get(f"/jobs/{job_id}/events", headers=alice)
    assert events.headers["content-type"].startswith("text/event-stream") and '"status":"done"' in events.text

    answer = client.post("/ai/query", json={"question": "vegetation since 2025"}, headers=alice).json()
    assert answer["understood"] and len(answer["timeseries"]["points"]) == 2
    assert client.post(f"/ai/brief/{aoi_id}", headers=alice).json()["source"] == "template"

    # Refreshing finds nothing new, and deleting removes everything.
    client.post(f"/aois/{aoi_id}/refresh", headers=alice)
    work_once()
    assert len(client.get(f"/aois/{aoi_id}/observations", headers=alice).json()) == 3
    assert client.delete(f"/aois/{aoi_id}", headers=alice).status_code == 204
    assert db.scalar(text("SELECT count(*) FROM observations WHERE aoi_id = :id"), {"id": aoi_id}) == 0


def test_crashing_job_is_not_retried_for_ever(client, alice, aoi_id, db):
    db.execute(
        text("UPDATE jobs SET status='running', attempts=3, heartbeat_at=now() - interval '1 hour' WHERE aoi_id=:id"),
        {"id": aoi_id},
    )
    db.execute(text("DELETE FROM jobs WHERE aoi_id <> :id"), {"id": aoi_id})
    db.commit()
    assert work_once() is False
    assert client.get(f"/aois/{aoi_id}", headers=alice).json()["latest_job"]["status"] == "failed"

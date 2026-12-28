import time
import uuid

import pytest
from sqlalchemy import text

from tests.conftest import AOI, token


def test_health_is_public(client):
    assert client.get("/health").json() == {"status": "ok", "db": "ok"}


def test_ai_coordinates_use_the_area_centroid_without_returning_a_chart(client, alice):
    created = client.post("/aois", json=AOI, headers=alice)
    assert created.status_code == 201
    aoi_id = created.json()["aoi"]["id"]

    response = client.post(
        "/ai/query",
        json={"question": "What are this place's coordinates?", "current_aoi_id": aoi_id},
        headers=alice,
    )

    assert response.status_code == 200
    result = response.json()
    assert result["intent"] == "coordinates"
    assert result["timeseries"] is None
    assert "centroid" in result["message"]
    assert "6.60200° N, 3.35100° E" in result["message"]


def test_ai_image_capability_question_does_not_return_a_chart(client, alice):
    created = client.post("/aois", json=AOI, headers=alice)
    aoi_id = created.json()["aoi"]["id"]

    response = client.post(
        "/ai/query",
        json={"question": "Can you show me a satellite image?", "current_aoi_id": aoi_id},
        headers=alice,
    )

    assert response.status_code == 200
    result = response.json()
    assert result["intent"] == "capabilities"
    assert result["timeseries"] is None
    assert "does not display Sentinel raster imagery" in result["message"]


def test_ai_state_question_uses_offline_boundary_data(client, alice):
    created = client.post("/aois", json=AOI, headers=alice)
    aoi_id = created.json()["aoi"]["id"]

    response = client.post(
        "/ai/query",
        json={"question": "Which state is closest to the area?", "current_aoi_id": aoi_id},
        headers=alice,
    )

    assert response.status_code == 200
    result = response.json()
    assert result["intent"] == "location"
    assert result["timeseries"] is None
    assert "Lagos, Nigeria" in result["message"]
    assert "geoBoundaries/GRID3" in result["message"]


def test_ai_distance_between_areas_uses_saved_area_centroids(client, alice):
    origin = client.post("/aois", json=AOI | {"name": "Origin area"}, headers=alice).json()["aoi"]
    target_geometry = {
        "type": "Polygon",
        "coordinates": [[[3.365, 6.596], [3.377, 6.596], [3.377, 6.608], [3.365, 6.608], [3.365, 6.596]]],
    }
    client.post(
        "/aois",
        json=AOI | {"name": "Target area", "geometry": target_geometry},
        headers=alice,
    )

    response = client.post(
        "/ai/query",
        json={"question": "How far is Origin area from Target area?", "current_aoi_id": origin["id"]},
        headers=alice,
    )

    assert response.status_code == 200
    result = response.json()
    assert result["intent"] == "distance"
    assert result["timeseries"] is None
    assert "centroids" in result["message"]
    assert "km apart" in result["message"]

    nearest = client.post(
        "/ai/query",
        json={"question": "Which saved area is nearest to this area?", "current_aoi_id": origin["id"]},
        headers=alice,
    )
    assert nearest.status_code == 200
    assert "Target area" in nearest.json()["message"]


def test_ai_distance_to_explicit_coordinate_uses_geojson_order(client, alice):
    created = client.post("/aois", json=AOI, headers=alice).json()["aoi"]

    response = client.post(
        "/ai/query",
        json={"question": "How far is this area from [3.4, 6.5]?", "current_aoi_id": created["id"]},
        headers=alice,
    )

    assert response.status_code == 200
    result = response.json()
    assert result["intent"] == "distance"
    assert "longitude 3.4, latitude 6.5" in result["message"]
    assert "km from the supplied point" in result["message"]


def test_ai_distance_rejects_out_of_range_coordinates(client, alice):
    created = client.post("/aois", json=AOI, headers=alice).json()["aoi"]

    response = client.post(
        "/ai/query",
        json={"question": "How far is this area from [190, 95]?", "current_aoi_id": created["id"]},
        headers=alice,
    )

    assert response.status_code == 200
    result = response.json()
    assert result["intent"] == "distance"
    assert "outside the WGS 84 range" in result["message"]


def test_dashboard_needs_a_valid_token(client):
    user = uuid.uuid4()
    assert client.get("/aois").status_code == 401
    assert client.get("/aois", headers=token(user)).status_code == 200
    assert client.get("/aois", headers=token(user, exp=time.time() - 5)).status_code == 401
    assert client.get("/aois", headers=token(user, aud="anon")).status_code == 401
    assert client.get("/aois", headers={"Authorization": "Bearer nonsense"}).status_code == 401
    assert client.post("/auth/dev-login", json={"email": "a@b.c"}).status_code == 404  # off by default


def test_create_aoi_stores_geometry_and_queues_a_job(client, alice, db):
    created = client.post("/aois", json=AOI, headers=alice).json()
    assert created["job"]["status"] == "queued"
    assert created["aoi"]["area_km2"] == pytest.approx(1.76, abs=0.01)
    index = db.scalar(text("SELECT indexdef FROM pg_indexes WHERE indexname = 'idx_aois_geom'"))
    assert "USING gist" in index
    # a second request while one is waiting must not queue a duplicate
    again = client.post(f"/aois/{created['aoi']['id']}/refresh", headers=alice).json()
    assert again["id"] == created["job"]["id"]


def test_errors_share_one_shape(client, alice):
    too_big = AOI | {"geometry": {"type": "Polygon", "coordinates": [[[3, 6], [4, 6], [4, 7], [3, 7], [3, 6]]]}}
    for body in (too_big, AOI | {"name": "   "}, {}):
        response = client.post("/aois", json=body, headers=alice)
        assert response.status_code == 422
        assert response.json()["error"]["message"]
    huge = client.post("/aois", content=b"x" * 300_000, headers=alice)
    assert huge.status_code == 413 and huge.json()["error"]["code"] == "too_large"


def test_users_cannot_reach_each_other(client, alice, bob, aoi_id):
    job_id = client.get(f"/aois/{aoi_id}", headers=alice).json()["latest_job"]["id"]
    key_id = client.post("/keys", json={"name": "k"}, headers=alice).json()["id"]
    attempts = [
        ("GET", f"/aois/{aoi_id}"),
        ("DELETE", f"/aois/{aoi_id}"),
        ("POST", f"/aois/{aoi_id}/refresh"),
        ("GET", f"/aois/{aoi_id}/timeseries"),
        ("GET", f"/aois/{aoi_id}/observations"),
        ("GET", f"/aois/{aoi_id}/alerts"),
        ("GET", f"/jobs/{job_id}"),
        ("GET", f"/jobs/{job_id}/events"),
        ("POST", f"/ai/brief/{aoi_id}"),
        ("DELETE", f"/keys/{key_id}"),
    ]
    for method, path in attempts:
        assert client.request(method, path, headers=bob).status_code == 404, path
    assert client.get("/aois", headers=bob).json() == []
    bobs_key = client.post("/keys", json={"name": "k"}, headers=bob).json()["key"]
    assert client.get(f"/v1/aois/{aoi_id}/timeseries", headers={"X-API-Key": bobs_key}).status_code == 404
    assert client.get(f"/aois/{aoi_id}", headers=alice).status_code == 200  # still there


def test_admin_view_needs_the_role(client, db):
    user = uuid.uuid4()
    assert client.get("/admin/jobs", headers=token(user)).status_code == 403
    db.execute(text("UPDATE profiles SET role = 'admin' WHERE user_id = :id"), {"id": user})
    db.commit()
    assert client.get("/admin/jobs", headers=token(user)).status_code == 200


def test_api_key_lifecycle(client, alice, aoi_id, db):
    created = client.post("/keys", json={"name": "script"}, headers=alice).json()
    key = {"X-API-Key": created["key"]}
    assert client.get("/v1/aois", headers=key).json()[0]["id"] == aoi_id
    assert client.get(f"/v1/aois/{aoi_id}/timeseries", headers=key).status_code == 200

    listed = client.get("/keys", headers=alice).json()[0]
    assert "key" not in listed and listed["last_used_at"]
    stored = db.scalar(text("SELECT api_keys::text FROM api_keys WHERE id = :id"), {"id": created["id"]})
    assert created["key"] not in stored

    assert client.get("/aois", headers=key).status_code == 401  # keys do not open the dashboard routes
    client.delete(f"/keys/{created['id']}", headers=alice)
    assert client.get("/v1/aois", headers=key).status_code == 401
    assert client.get("/v1/aois").status_code == 401


def test_rate_limit(client, alice):
    key = {"X-API-Key": client.post("/keys", json={"name": "busy"}, headers=alice).json()["key"]}
    codes = [client.get("/v1/aois", headers=key).status_code for _ in range(61)]
    assert codes[:60] == [200] * 60
    assert codes[60] == 429

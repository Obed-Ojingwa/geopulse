"""API tests run against a real PostGIS database, because the schema and queries depend on it.

Set TEST_DATABASE_URL to use another server. The database named there is dropped and recreated.
"""

import os
import time
import uuid

import jwt
import psycopg
import pytest

TEST_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://geopulse:geopulse@localhost:5433/geopulse_test")
SECRET = "test-secret-that-is-long-enough-for-hs256"

# Must be set before anything imports app.config
os.environ.update(
    DATABASE_URL=TEST_URL,
    SUPABASE_JWT_SECRET=SECRET,
    SUPABASE_URL="",
    DEV_LOGIN="false",
    GEMINI_API_KEY="",
    RUN_WORKER="false",
)


@pytest.fixture(scope="session")
def database():
    server, _, name = TEST_URL.rpartition("/")
    assert name.endswith("_test"), "refusing to recreate a database not named *_test"
    try:
        admin = psycopg.connect(f"{server}/postgres", autocommit=True, connect_timeout=5)
    except psycopg.OperationalError as exc:
        pytest.fail(f"PostGIS is not running, start it with `docker compose up -d db`: {exc}")
    with admin:
        admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        admin.execute(f'CREATE DATABASE "{name}"')

    from alembic.config import Config

    from alembic import command

    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture
def db(database):
    from app.db import SessionLocal

    with SessionLocal() as session:
        yield session


@pytest.fixture
def client(database):
    from fastapi.testclient import TestClient

    from app.main import app
    from app.ratelimit import limiter

    limiter.reset()
    with TestClient(app) as test_client:
        yield test_client


def token(user_id: uuid.UUID, **overrides) -> dict[str, str]:
    claims = {"sub": str(user_id), "email": "t@example.com", "aud": "authenticated", "exp": time.time() + 600}
    return {"Authorization": "Bearer " + jwt.encode(claims | overrides, SECRET, algorithm="HS256")}


@pytest.fixture
def alice() -> dict[str, str]:
    return token(uuid.uuid4())


@pytest.fixture
def bob() -> dict[str, str]:
    return token(uuid.uuid4())


SQUARE = {
    "type": "Polygon",
    "coordinates": [[[3.345, 6.596], [3.357, 6.596], [3.357, 6.608], [3.345, 6.608], [3.345, 6.596]]],
}
AOI = {"name": "Test farm", "geometry": SQUARE, "date_from": "2025-01-01", "date_to": "2025-12-31"}


@pytest.fixture
def aoi_id(client, alice) -> str:
    response = client.post("/aois", json=AOI, headers=alice)
    assert response.status_code == 201, response.text
    return response.json()["aoi"]["id"]

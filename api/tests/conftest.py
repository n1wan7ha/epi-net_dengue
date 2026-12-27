"""A fresh test database on the PostGIS server named by TEST_DATABASE_URL.

Locally: start the Docker database (see api/README.md) and run
    uv run --env-file .env pytest
TEST_DATABASE_URL defaults to DATABASE_URL with the database name epinet_test.
"""

from __future__ import annotations

import base64
import json
import os
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from epinet_api import cli, mock, registry
from epinet_api.config import Settings
from epinet_api.main import create_app

REPO = Path(__file__).resolve().parents[2]
TEST_DB = "epinet_test"
API_PASSWORD = os.environ.get("API_DB_PASSWORD") or "test-only-password"
GATE = ("demo", "test-gate-password")
USER_PASSWORD = "test-user-password"
COLOMBO = "LKA.001.001"


def _server_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL or DATABASE_URL to a PostGIS server")
    return url


def _with_db(url: str, dbname: str, **changes: str) -> str:
    parts = conninfo_to_dict(url) | {"dbname": dbname} | changes
    return make_conninfo(**parts)  # type: ignore[arg-type]


@pytest.fixture(scope="session")
def owner_url() -> str:
    server = _server_url()
    with psycopg.connect(_with_db(server, "postgres"), autocommit=True) as admin:
        admin.execute(f"drop database if exists {TEST_DB} with (force)")
        admin.execute(f"create database {TEST_DB}")
    url = _with_db(server, TEST_DB)
    with psycopg.connect(url) as conn:
        cli.migrate(conn, API_PASSWORD)
        mock.seed(conn, REPO / "web" / "public" / "data" / "districts.geojson")
        registry.load(conn)
        mock.load_forecasts(conn, Path(__file__).parent / "forecast.json")
        mock.load_drivers(conn, Path(__file__).parent / "drivers.json")
    return url


@pytest.fixture(scope="session")
def owner(owner_url: str) -> Iterator[psycopg.Connection[Any]]:
    with psycopg.connect(owner_url, autocommit=True) as conn:
        yield conn


@pytest.fixture(scope="session")
def settings(owner_url: str) -> Settings:
    api_url = _with_db(owner_url, TEST_DB, user="epinet_api", password=API_PASSWORD)
    return Settings(
        database_url=api_url,
        jwt_secret="test-secret-" + "x" * 32,
        gate_user=GATE[0],
        gate_password=GATE[1],
        user_password=USER_PASSWORD,
        reports_per_hour=10_000,
        lookups_per_hour=10_000,
    )


@pytest.fixture(scope="session")
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as c:
        yield c


def basic() -> dict[str, str]:
    raw = base64.b64encode(f"{GATE[0]}:{GATE[1]}".encode()).decode()
    return {"Authorization": f"Basic {raw}"}


USERNAMES = {
    "citizen": "citizen.1",
    "phi": "phi.colombo.1a",
    "moh_officer": "moh.colombo.1",
    "rdhs": "rdhs.colombo",
    "admin": "admin",
}


@pytest.fixture(scope="session")
def headers(client: TestClient) -> dict[str, dict[str, str]]:
    """Request headers for each of the six roles."""
    found = {"anon": basic()}
    for role, username in USERNAMES.items():
        found[role] = sign_in(client, username)
    return found


def sign_in(client: TestClient, username: str) -> dict[str, str]:
    r = client.post(
        "/api/v1/demo/token",
        json={"username": username, "password": USER_PASSWORD},
        headers=basic(),
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def user_id(owner: psycopg.Connection[Any], username: str) -> str:
    row = owner.execute("select id from demo.users where username = %s", [username]).fetchone()
    assert row is not None
    return str(row[0])


def inside(owner: psycopg.Connection[Any], area: str, shift_m: float = 0) -> tuple[float, float]:
    """(lng, lat) of a point inside an MOH area, moved east by shift_m metres."""
    row = owner.execute(
        """select st_x(p), st_y(p) from (select st_transform(st_translate(
               st_transform(st_pointonsurface(geom), 5234), %s, 0), 4326) as p
           from demo.moh_areas where id = %s) s""",
        [shift_m, area],
    ).fetchone()
    assert row is not None
    return float(row[0]), float(row[1])


def new_cluster(owner: psycopg.Connection[Any], area: str) -> str:
    """A NEW cluster of one fresh report, away from every other report."""
    lng, lat = inside(owner, area, shift_m=0)
    for attempt in range(200):
        lng, lat = inside(owner, area, shift_m=150 * (attempt + 1) * (-1) ** attempt)
        row = owner.execute(
            """select st_covers(geom, st_setsrid(st_makepoint(%s, %s), 4326)) and not exists (
                   select 1 from demo.reports r where st_dwithin(st_transform(r.geom, 5234),
                   st_transform(st_setsrid(st_makepoint(%s, %s), 4326), 5234), 60))
               from demo.moh_areas where id = %s""",
            [lng, lat, lng, lat, area],
        ).fetchone()
        if row and row[0]:
            break
    row = owner.execute(
        "select cluster_id from demo.record_report('drain', %s, %s, %s, %s, null, null, null, null,"
        " now())",
        [lng, lat, b"x" * 32, uuid.uuid4()],
    ).fetchone()
    assert row is not None and row[0] is not None
    return str(row[0])


def new_task(owner: psycopg.Connection[Any], area: str, phi: str) -> str:
    cluster = new_cluster(owner, area)
    officer = owner.execute(
        "select id from demo.users where app_role = 'moh_officer' and moh_id = %s", [area]
    ).fetchone()
    assert officer is not None
    row = owner.execute(
        """insert into demo.tasks (cluster_id, moh_id, assigned_phi, priority, due_at, created_by)
           values (%s, %s, %s, 'ROUTINE', now() + interval '48 hours', %s) returning id""",
        [cluster, area, phi, officer[0]],
    ).fetchone()
    assert row is not None
    owner.execute("update demo.clusters set status = 'TASKED' where id = %s", [cluster])
    return str(row[0])


def as_role(owner: psycopg.Connection[Any], claims: dict[str, Any]) -> None:
    """Switch the owner connection's current transaction to demo_user with these claims."""
    owner.execute("set local role demo_user")
    owner.execute("select set_config('request.jwt.claims', %s, true)", [json.dumps(claims)])

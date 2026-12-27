"""Row-level rules, and the database enforcing them even when the API is bypassed."""

from __future__ import annotations

import io
import time
import uuid
from typing import Any

import jwt
import psycopg
import pytest
from conftest import (
    COLOMBO,
    as_role,
    basic,
    inside,
    new_cluster,
    new_task,
    sign_in,
    user_id,
)
from fastapi.testclient import TestClient
from PIL import Image

from epinet_api import auth
from epinet_api.config import Settings
from epinet_api.limits import Limiter

AREA, OTHER_AREA = COLOMBO + "-M1", COLOMBO + "-M2"


# The gate ---------------------------------------------------------------------------------


def test_nothing_without_the_demo_password(client: TestClient) -> None:
    r = client.get("/api/v1/forecasts", params={"district_id": COLOMBO})
    assert r.status_code == 401
    assert r.headers["www-authenticate"].startswith("Basic")
    assert r.headers["x-robots-tag"] == "noindex, nofollow"
    wrong = client.get("/", headers={"Authorization": "Basic ZGVtbzpub3Bl"})  # demo:nope
    assert wrong.status_code == 401
    assert client.get("/healthz").status_code == 200


def test_expired_or_forged_tokens_are_refused(client: TestClient, settings: Settings) -> None:
    expired = auth.issue(
        Settings(**{**settings.__dict__, "token_minutes": -1}),
        auth.Caller("admin", str(uuid.uuid4())),
    )
    forged = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "app_role": "admin",
            "iss": auth.ISSUER,
            "aud": auth.AUDIENCE,
            "iat": int(time.time()),
            "exp": int(time.time()) + 600,
        },
        "not-the-secret-" + "y" * 32,
        algorithm="HS256",
    )
    for token in (expired, forged):
        r = client.get("/", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 401
        assert "invalid_token" in r.headers["www-authenticate"]


def test_wrong_demo_account_password(client: TestClient) -> None:
    r = client.post(
        "/api/v1/demo/token", json={"username": "admin", "password": "wrong"}, headers=basic()
    )
    assert r.status_code == 401


# MOH areas and districts ------------------------------------------------------------------


def test_officer_cannot_task_another_areas_cluster(
    client: TestClient, owner: psycopg.Connection[Any]
) -> None:
    cluster = new_cluster(owner, AREA)
    other_officer = sign_in(client, "moh.colombo.2")
    body = {"assigned_phi_id": user_id(owner, "phi.colombo.2a")}
    r = client.post(f"/api/v1/reports/{cluster}/convert-to-task", json=body, headers=other_officer)
    assert r.status_code == 404  # it does not exist for them


def test_officer_must_assign_a_phi_from_the_area(
    client: TestClient, owner: psycopg.Connection[Any]
) -> None:
    cluster = new_cluster(owner, AREA)
    body = {"assigned_phi_id": user_id(owner, "phi.colombo.2a")}
    r = client.post(
        f"/api/v1/reports/{cluster}/convert-to-task",
        json=body,
        headers=sign_in(client, "moh.colombo.1"),
    )
    assert r.status_code == 422


def test_the_database_refuses_a_task_in_another_area(owner: psycopg.Connection[Any]) -> None:
    """Even with the API's checks skipped, row-level security stops it."""
    cluster = new_cluster(owner, OTHER_AREA)
    officer = user_id(owner, "moh.colombo.1")
    other_phi = user_id(owner, "phi.colombo.2a")  # looked up first: the officer cannot see them
    claims = {"sub": officer, "app_role": "moh_officer", "moh_id": AREA, "district_code": COLOMBO}
    with pytest.raises(psycopg.errors.InsufficientPrivilege), owner.transaction():
        as_role(owner, claims)
        owner.execute(
            """insert into demo.tasks (cluster_id, moh_id, assigned_phi, priority, due_at,
                                       created_by)
               values (%s, %s, %s, 'ROUTINE', now(), %s)""",
            [cluster, OTHER_AREA, other_phi, officer],
        )


def test_each_role_sees_only_its_own_rows(owner: psycopg.Connection[Any]) -> None:
    def visible(claims: dict[str, Any], query: str) -> int:
        with owner.transaction():
            as_role(owner, claims)
            row = owner.execute(query).fetchone()
            assert row is not None
            result = int(row[0])
        return result

    officer = {
        "sub": user_id(owner, "moh.colombo.1"),
        "app_role": "moh_officer",
        "moh_id": AREA,
        "district_code": COLOMBO,
    }
    rdhs = {"sub": user_id(owner, "rdhs.colombo"), "app_role": "rdhs", "district_code": COLOMBO}
    citizen = {"sub": user_id(owner, "citizen.2"), "app_role": "citizen"}
    phi = {
        "sub": user_id(owner, "phi.colombo.1a"),
        "app_role": "phi",
        "moh_id": AREA,
        "district_code": COLOMBO,
    }

    assert visible(officer, f"select count(*) from demo.clusters where moh_id <> '{AREA}'") == 0
    assert visible(officer, f"select count(*) from demo.clusters where moh_id = '{AREA}'") > 0
    assert visible(rdhs, "select count(distinct moh_id) from demo.clusters") <= 3
    assert (
        visible(rdhs, f"select count(*) from demo.clusters where moh_id not like '{COLOMBO}-%'")
        == 0
    )
    assert (
        visible(
            citizen, f"select count(*) from demo.reports where reporter_id <> '{citizen['sub']}'"
        )
        == 0
    )
    assert (
        visible(phi, f"select count(*) from demo.tasks where assigned_phi <> '{phi['sub']}'") == 0
    )
    assert visible(phi, "select count(*) from demo.users") == 1  # only themselves
    assert visible(officer, "select count(*) from demo.audit_log") == 0


def test_hidden_columns_and_tables(owner: psycopg.Connection[Any]) -> None:
    admin = {"sub": user_id(owner, "admin"), "app_role": "admin"}
    with pytest.raises(psycopg.errors.InsufficientPrivilege), owner.transaction():
        as_role(owner, admin)
        owner.execute("select token_hash from demo.reports limit 1")  # not even the admin
    with pytest.raises(psycopg.errors.InsufficientPrivilege), owner.transaction():
        owner.execute("set local role demo_anon")
        owner.execute("select count(*) from demo.reports")


def test_the_api_login_alone_reads_nothing(settings: Settings) -> None:
    with (
        psycopg.connect(settings.database_url) as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
    ):
        conn.execute("select count(*) from demo.districts")


# Offline sync -----------------------------------------------------------------------------


def _mutation(task: str, key: str | None = None) -> dict[str, Any]:
    return {
        "client_mutation_uuid": key or str(uuid.uuid4()),
        "task_id": task,
        "inspected_at": "2026-12-26T09:00:00+05:30",
        "larvicide_bti_g": 25,
        "wet_containers": 3,
        "positive_containers": 0,
    }


def test_a_replayed_sync_is_stored_once(client: TestClient, owner: psycopg.Connection[Any]) -> None:
    task = new_task(owner, AREA, user_id(owner, "phi.colombo.1a"))
    phi = sign_in(client, "phi.colombo.1a")
    body = {"mutations": [_mutation(task)]}
    key = body["mutations"][0]["client_mutation_uuid"]
    for _ in range(3):  # the phone retries after losing the answer
        r = client.post("/api/v1/inspections/sync", json=body, headers=phi)
        assert r.json()["acknowledged_uuids"] == [key]
    row = owner.execute(
        "select count(*) from demo.inspections where client_mutation_uuid = %s", [key]
    ).fetchone()
    assert row is not None and row[0] == 1
    status = owner.execute(
        "select t.status, c.status from demo.tasks t join demo.clusters c on c.id = t.cluster_id"
        " where t.id = %s",
        [task],
    ).fetchone()
    assert status == ("DONE", "RESOLVED")


def test_sync_keeps_good_records_and_reports_bad_ones(
    client: TestClient, owner: psycopg.Connection[Any]
) -> None:
    mine = new_task(owner, AREA, user_id(owner, "phi.colombo.1a"))
    theirs = new_task(owner, AREA, user_id(owner, "phi.colombo.1b"))
    bad_counts = _mutation(mine) | {"wet_containers": 1, "positive_containers": 2}
    body = {"mutations": [_mutation(theirs), bad_counts, _mutation(mine)]}
    r = client.post(
        "/api/v1/inspections/sync", json=body, headers=sign_in(client, "phi.colombo.1a")
    )
    assert r.status_code == 200
    reasons = [c["reason"] for c in r.json()["conflicts"]]
    assert reasons == ["not your task", "invalid values"]
    assert r.json()["acknowledged_uuids"] == [body["mutations"][2]["client_mutation_uuid"]]


# Reports and tracking ---------------------------------------------------------------------


def test_tracking_needs_the_right_token(client: TestClient, owner: psycopg.Connection[Any]) -> None:
    lng, lat = inside(owner, AREA)
    data = {
        "lat": str(lat),
        "lng": str(lng),
        "category": "container",
        "consent_pdpa": "true",
        "client_uuid": str(uuid.uuid4()),
    }
    made = client.post("/api/v1/reports", data=data, headers=basic())
    assert made.status_code == 201
    ref, token = made.json()["public_ref"], made.json()["private_token"]
    url = "/api/v1/report-tracking/lookup"
    wrong = client.post(
        url, json={"public_ref": ref, "private_token": "tkn_wrong"}, headers=basic()
    )
    missing = client.post(
        url, json={"public_ref": "RPT-20200101-9999", "private_token": token}, headers=basic()
    )
    assert wrong.status_code == missing.status_code == 404  # the same answer: nothing to learn
    right = client.post(url, json={"public_ref": ref, "private_token": token}, headers=basic())
    assert right.status_code == 200
    assert right.json()["stage"] == 1 and right.json()["status"] == "SUBMITTED"
    again = client.post("/api/v1/reports", data=data, headers=basic())  # same client_uuid
    assert again.status_code == 200
    assert again.json()["public_ref"] == ref and again.json()["private_token"] is None


def test_report_needs_consent_and_a_place_in_sri_lanka(client: TestClient) -> None:
    base = {
        "lat": "6.9",
        "lng": "79.86",
        "category": "tyre",
        "consent_pdpa": "true",
        "client_uuid": str(uuid.uuid4()),
    }
    for change in ({"consent_pdpa": "false"}, {"lat": "13.0"}, {"category": "car"}):
        r = client.post("/api/v1/reports", data=base | change, headers=basic())
        assert r.status_code == 422


def test_photo_loses_its_hidden_data(client: TestClient, owner: psycopg.Connection[Any]) -> None:
    image = Image.new("RGB", (2400, 1200), "green")
    exif = Image.Exif()
    exif[0x0110] = "Test phone"  # camera model
    exif[0x8825] = {2: (6.0, 55.0, 0.0)}  # GPS latitude
    raw = io.BytesIO()
    image.save(raw, "JPEG", exif=exif)
    lng, lat = inside(owner, AREA)
    data = {
        "lat": str(lat),
        "lng": str(lng),
        "category": "other",
        "consent_pdpa": "true",
        "client_uuid": str(uuid.uuid4()),
    }
    r = client.post(
        "/api/v1/reports",
        data=data,
        files={"photo": ("p.jpg", raw.getvalue(), "image/jpeg")},
        headers=basic(),
    )
    assert r.status_code == 201, r.text
    row = owner.execute(
        "select photo from demo.reports where public_ref = %s", [r.json()["public_ref"]]
    ).fetchone()
    assert row is not None
    stored = Image.open(io.BytesIO(row[0]))
    assert not stored.getexif()
    assert "exif" not in stored.info and "icc_profile" not in stored.info
    assert max(stored.size) == 1600


def test_not_a_photo(client: TestClient, owner: psycopg.Connection[Any]) -> None:
    lng, lat = inside(owner, AREA)
    data = {
        "lat": str(lat),
        "lng": str(lng),
        "category": "other",
        "consent_pdpa": "true",
        "client_uuid": str(uuid.uuid4()),
    }
    r = client.post(
        "/api/v1/reports",
        data=data,
        files={"photo": ("p.jpg", b"not an image", "image/jpeg")},
        headers=basic(),
    )
    assert r.status_code == 422


def test_nearby_reports_join_one_cluster(owner: psycopg.Connection[Any]) -> None:
    lng, lat = inside(owner, OTHER_AREA, shift_m=-3000)
    first = new_point_report(owner, lng, lat, "construction")
    near = new_point_report(owner, lng + 0.0002, lat, "construction")  # about 22 m
    other_kind = new_point_report(owner, lng, lat, "tyre")
    assert first == near != other_kind


def new_point_report(owner: psycopg.Connection[Any], lng: float, lat: float, kind: str) -> str:
    row = owner.execute(
        "select cluster_id from demo.record_report(%s, %s, %s, %s, %s, null, null, null, null,"
        " now())",
        [kind, lng, lat, b"x" * 32, uuid.uuid4()],
    ).fetchone()
    assert row is not None
    return str(row[0])


# The public grid --------------------------------------------------------------------------


def test_grid_cells_need_five_reports(owner: psycopg.Connection[Any]) -> None:
    """Point Pedro, at the island's northern tip, where the mock data puts no reports."""
    lng, lat = 80.2335, 9.8235
    owner.execute(
        "delete from demo.reports where st_dwithin(geom::geography,"
        " st_setsrid(st_makepoint(%s, %s), 4326)::geography, 4000)",
        [lng, lat],
    )
    z = 14
    x, y = _tile(lng, lat, z)

    def tile_size() -> int:
        row = owner.execute("select length(demo.public_grid_tile(%s, %s, %s))", [z, x, y])
        found = row.fetchone()
        assert found is not None
        return int(found[0])

    for n in range(5):
        assert tile_size() == 0, f"a cell with {n} reports must not show"
        new_point_report(owner, lng + n * 0.00001, lat, "other")
    assert tile_size() > 0


def _tile(lng: float, lat: float, z: int) -> tuple[int, int]:
    import math

    n = 2**z
    x = int((lng + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return x, y


def test_limiter() -> None:
    limit = Limiter(2)
    assert limit.allow("a", 0) and limit.allow("a", 1)
    assert not limit.allow("a", 2)
    assert limit.allow("b", 2)
    assert limit.allow("a", 3601)

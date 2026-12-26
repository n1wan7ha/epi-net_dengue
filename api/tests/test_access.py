"""The access matrix: 6 roles x 7 endpoints = 42 checks (NFR3).

Each endpoint is called the way an allowed caller would call it, by every role, and the
status must be exactly the expected one: allowed roles succeed, the anonymous public gets
401 where a sign-in is needed, and signed-in roles that may not act get 403.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import psycopg
import pytest
from conftest import COLOMBO, inside, new_cluster, new_task, user_id
from fastapi.testclient import TestClient
from httpx import Response

ROLES = ("anon", "citizen", "phi", "moh_officer", "rdhs", "admin")
AREA = COLOMBO + "-M1"  # the area of the signed-in MOH officer and PHI

EXPECTED: dict[str, dict[str, int]] = {
    "1 forecasts": dict.fromkeys(ROLES, 200),
    "2 tiles": dict.fromkeys(ROLES, 200),
    "3 submit report": {
        "anon": 201,
        "citizen": 201,
        "phi": 403,
        "moh_officer": 403,
        "rdhs": 403,
        "admin": 403,
    },
    "4 track report": {
        "anon": 200,
        "citizen": 200,
        "phi": 403,
        "moh_officer": 403,
        "rdhs": 403,
        "admin": 403,
    },
    "5 convert to task": {
        "anon": 401,
        "citizen": 403,
        "phi": 403,
        "moh_officer": 201,
        "rdhs": 403,
        "admin": 201,
    },
    "6 sync inspections": {
        "anon": 401,
        "citizen": 403,
        "phi": 200,
        "moh_officer": 403,
        "rdhs": 403,
        "admin": 403,
    },
    "7 upload bulletin": {
        "anon": 401,
        "citizen": 403,
        "phi": 403,
        "moh_officer": 202,
        "rdhs": 403,
        "admin": 202,
    },
}
Call = Callable[[TestClient, dict[str, str], psycopg.Connection[Any]], Response]


def forecasts(client: TestClient, h: dict[str, str], owner: psycopg.Connection[Any]) -> Response:
    return client.get("/api/v1/forecasts", params={"district_id": COLOMBO}, headers=h)


def tiles(client: TestClient, h: dict[str, str], owner: psycopg.Connection[Any]) -> Response:
    r = client.get("/api/v1/tiles/7/92/61.mvt", headers=h)  # the tile with Colombo
    if r.status_code == 200:
        assert r.headers["content-type"] == "application/vnd.mapbox-vector-tile"
        assert len(r.content) > 100
    return r


def submit(client: TestClient, h: dict[str, str], owner: psycopg.Connection[Any]) -> Response:
    lng, lat = inside(owner, AREA)
    data = {
        "lat": str(lat),
        "lng": str(lng),
        "category": "tyre",
        "consent_pdpa": "true",
        "client_uuid": str(uuid.uuid4()),
    }
    return client.post("/api/v1/reports", data=data, headers=h)


def track(client: TestClient, h: dict[str, str], owner: psycopg.Connection[Any]) -> Response:
    # The same caller reports first (staff are refused there too, so use the public gate
    # for them: the lookup must then still refuse their role).
    first = submit(client, h, owner)
    if first.status_code != 201:
        from conftest import basic

        first = submit(client, basic(), owner)
    body = {
        "public_ref": first.json()["public_ref"],
        "private_token": first.json()["private_token"],
    }
    return client.post("/api/v1/report-tracking/lookup", json=body, headers=h)


def convert(client: TestClient, h: dict[str, str], owner: psycopg.Connection[Any]) -> Response:
    cluster = new_cluster(owner, AREA)
    body = {"assigned_phi_id": user_id(owner, "phi.colombo.1a"), "due_hours": 48}
    return client.post(f"/api/v1/reports/{cluster}/convert-to-task", json=body, headers=h)


def sync(client: TestClient, h: dict[str, str], owner: psycopg.Connection[Any]) -> Response:
    task = new_task(owner, AREA, user_id(owner, "phi.colombo.1a"))
    body = {
        "mutations": [
            {
                "client_mutation_uuid": str(uuid.uuid4()),
                "task_id": task,
                "inspected_at": "2026-12-26T08:00:00+05:30",
                "larvicide_bti_g": 50,
                "wet_containers": 4,
                "positive_containers": 1,
                "action_notes": "test",
            }
        ]
    }
    r = client.post("/api/v1/inspections/sync", json=body, headers=h)
    if r.status_code == 200:
        assert r.json()["acknowledged_uuids"] == [body["mutations"][0]["client_mutation_uuid"]]
    return r


def upload(client: TestClient, h: dict[str, str], owner: psycopg.Connection[Any]) -> Response:
    pdf = b"%PDF-1.4\n% test " + uuid.uuid4().bytes + b"\n%%EOF\n"
    return client.post(
        "/api/v1/admin/ingest/upload",
        data={"reporting_week": "2026-W51"},
        files={"pdf_file": ("bulletin.pdf", pdf, "application/pdf")},
        headers=h,
    )


CALLS: dict[str, Call] = {
    "1 forecasts": forecasts,
    "2 tiles": tiles,
    "3 submit report": submit,
    "4 track report": track,
    "5 convert to task": convert,
    "6 sync inspections": sync,
    "7 upload bulletin": upload,
}


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("endpoint", list(EXPECTED))
def test_access_matrix(
    endpoint: str,
    role: str,
    client: TestClient,
    headers: dict[str, dict[str, str]],
    owner: psycopg.Connection[Any],
) -> None:
    r = CALLS[endpoint](client, headers[role], owner)
    assert r.status_code == EXPECTED[endpoint][role], r.text
    assert r.headers["x-robots-tag"] == "noindex, nofollow"
    if r.status_code >= 400:
        assert r.headers["content-type"] == "application/problem+json"
    if r.headers["content-type"].startswith("application/") and "json" in r.headers["content-type"]:
        assert r.json()["demo_mode"] is True


def test_the_matrix_has_42_checks() -> None:
    assert sum(len(v) for v in EXPECTED.values()) == 42

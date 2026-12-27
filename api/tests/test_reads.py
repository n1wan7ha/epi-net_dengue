"""The lists behind the demo screens show each role only its own rows."""

from __future__ import annotations

import uuid
from typing import Any

import psycopg
import pytest
from conftest import COLOMBO, basic, inside, new_cluster, new_task, sign_in, user_id
from fastapi.testclient import TestClient

from epinet_api.reads import sla_level

AREA = COLOMBO + "-M1"


def test_me(client: TestClient) -> None:
    assert client.get("/api/v1/me", headers=basic()).json()["role"] == "anon"
    me = client.get("/api/v1/me", headers=sign_in(client, "moh.colombo.1")).json()
    assert me["role"] == "moh_officer" and me["moh_id"] == AREA and me["district"] == "Colombo"


def test_triage_is_the_officers_area_only(
    client: TestClient, owner: psycopg.Connection[Any]
) -> None:
    new_cluster(owner, AREA)
    r = client.get(
        "/api/v1/triage", params={"show": "all"}, headers=sign_in(client, "moh.colombo.1")
    )
    assert r.status_code == 200
    areas = {c["moh_id"] for c in r.json()["clusters"]}
    assert areas == {AREA}
    rdhs = client.get(
        "/api/v1/triage", params={"show": "all"}, headers=sign_in(client, "rdhs.colombo")
    )
    assert {c["moh_id"][: len(COLOMBO)] for c in rdhs.json()["clusters"]} == {COLOMBO}
    assert (
        client.get("/api/v1/triage", headers=sign_in(client, "phi.colombo.1a")).status_code == 403
    )


def test_review_then_task(client: TestClient, owner: psycopg.Connection[Any]) -> None:
    cluster = new_cluster(owner, AREA)
    officer = sign_in(client, "moh.colombo.1")
    url = f"/api/v1/clusters/{cluster}/review"
    assert client.post(url, json={"decision": "VERIFIED"}, headers=officer).status_code == 200
    assert client.post(url, json={"decision": "VERIFIED"}, headers=officer).status_code == 409
    other = sign_in(client, "moh.colombo.2")
    fresh = new_cluster(owner, AREA)
    r = client.post(
        f"/api/v1/clusters/{fresh}/review", json={"decision": "REJECTED"}, headers=other
    )
    assert r.status_code == 404
    phis = client.get("/api/v1/phis", headers=officer).json()["phis"]
    assert {p["moh_id"] for p in phis} == {AREA}
    task = client.post(
        f"/api/v1/reports/{cluster}/convert-to-task",
        json={"assigned_phi_id": phis[0]["id"]},
        headers=officer,
    )
    assert task.status_code == 201  # a verified cluster can still be given out


def test_phi_sees_only_own_tasks(client: TestClient, owner: psycopg.Connection[Any]) -> None:
    mine = new_task(owner, AREA, user_id(owner, "phi.colombo.1a"))
    new_task(owner, AREA, user_id(owner, "phi.colombo.1b"))
    found = client.get("/api/v1/tasks", headers=sign_in(client, "phi.colombo.1a")).json()
    ids = {t["id"] for t in found["tasks"]}
    assert mine in ids
    officer = client.get("/api/v1/tasks", headers=sign_in(client, "moh.colombo.1")).json()
    assert len(officer["tasks"]) > len(ids)


def test_my_reports_and_audit(client: TestClient, owner: psycopg.Connection[Any]) -> None:
    citizen = sign_in(client, "citizen.3")
    lng, lat = inside(owner, AREA)
    data = {
        "lat": str(lat),
        "lng": str(lng),
        "category": "drain",
        "consent_pdpa": "true",
        "client_uuid": str(uuid.uuid4()),
    }
    ref = client.post("/api/v1/reports", data=data, headers=citizen).json()["public_ref"]
    mine = client.get("/api/v1/my-reports", headers=citizen).json()["reports"]
    assert ref in {r["public_ref"] for r in mine}
    assert client.get("/api/v1/audit", headers=sign_in(client, "admin")).status_code == 200
    assert client.get("/api/v1/audit", headers=sign_in(client, "moh.colombo.1")).status_code == 403


@pytest.mark.parametrize(
    ("status", "hours", "level"),
    [
        ("NEW", 10, "ON_TIME"),
        ("NEW", 50, "SUPERVISOR"),
        ("NEW", 80, "RDHS"),
        ("NEW", 100, "AUDIT"),
        ("VERIFIED", 100, None),
    ],
)
def test_sla_levels(status: str, hours: float, level: str | None) -> None:
    assert sla_level(status, hours) == level


def test_a_forecast_says_what_pushed_it(client: TestClient) -> None:
    r = client.get("/api/v1/forecasts", params={"district_id": "LKA.001.001"}, headers=basic())
    assert r.status_code == 200
    for week in r.json()["series"]:
        drivers = week["drivers"]
        assert drivers is not None
        total = drivers["expected"] + sum(drivers["groups"].values())
        assert abs(total - drivers["predicted"]) < 1e-3  # SHAP parts add up
        assert set(drivers["filled"]) <= set(drivers["groups"])


def test_the_ifrc_panel_sets_both_triggers_beside_the_forecast(client: TestClient) -> None:
    officer = sign_in(client, "moh.colombo.1")
    r = client.get("/api/v1/ifrc", headers=officer)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["protocol"]["number"] == "sEAP2024LK01"
    assert [t["id"] for t in body["triggers"]] == ["readiness", "national", "district"]
    colombo = body["districts"][0]
    assert (colombo["name"], colombo["target"], colombo["mine"]) == ("Colombo", True, True)
    reported = colombo["reported"]
    assert reported["met"] == (reported["cases"] > reported["line"])
    assert len(colombo["forecast"]) == 7
    for week in colombo["forecast"]:
        low, mid, high = week["cases"]
        assert low <= mid <= high
        assert 0 <= week["chance"] <= 1
    likely = [w["week_end"] for w in colombo["forecast"] if w["chance"] >= 0.5]
    assert colombo["first_likely"] == (likely[0] if likely else None)
    national = body["national"]
    assert national["line"] == 1500
    # Only Colombo is in the test data, so the national sums are marked incomplete.
    assert national["reported"]["complete"] is False
    assert all(not f["complete"] for f in national["forecast"])


def test_the_ifrc_panel_is_for_health_staff(client: TestClient) -> None:
    assert client.get("/api/v1/ifrc", headers=basic()).status_code == 401  # sign in first
    citizen = sign_in(client, "citizen.1")
    assert client.get("/api/v1/ifrc", headers=citizen).status_code == 403

"""The model registry: what the gate lets through, who may sign, and going back."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import psycopg
import pytest
from conftest import as_role, user_id
from fastapi.testclient import TestClient

from epinet_api import registry

Headers = dict[str, dict[str, str]]
FOREST, LIGHTGBM, ENSEMBLE = "forest-5-third", "lightgbm-15-0.05", "ensemble"


@pytest.fixture(autouse=True)
def fresh(owner: psycopg.Connection[Any]) -> Iterator[None]:
    """Start with the plan's model as champion and no bulletin waiting."""
    owner.execute("truncate demo.model_events restart identity")
    owner.execute("truncate demo.uploads cascade")
    registry.load(owner)
    yield
    owner.execute("truncate demo.uploads cascade")


def promote(client: TestClient, h: dict[str, str], model: str, **body: Any) -> tuple[int, str]:
    body = {"seen_champion": FOREST, "note": "Better on 2025.", **body}
    r = client.post(f"/api/v1/models/{model}/champion", json=body, headers=h)
    return r.status_code, r.json().get("detail", "")


def test_the_gate_on_the_real_scores(client: TestClient, headers: Headers) -> None:
    seen = client.get("/api/v1/models", headers=headers["admin"]).json()
    assert seen["champion"] == FOREST and seen["open_bulletins"] == 0
    versions = {v["id"]: v for v in seen["versions"]}
    checks = {k: (v["wis_ok"], v["coverage_ok"]) for k, v in versions.items() if k != FOREST}
    assert checks == {
        "forest-5-third-none": (True, False),  # ranges too wide
        ENSEMBLE: (True, False),
        LIGHTGBM: (True, True),
        "chronos-2": (True, True),
        "chronos-2-ft": (False, False),
        "sarima": (False, False),
        "seasonal-naive": (False, False),
    }
    assert versions[FOREST]["weeks_better"] == 0
    assert 0 < versions[LIGHTGBM]["weeks_better"] <= versions[LIGHTGBM]["weeks"]
    # The sealed hold-out starts on 29 December 2025.
    assert all(v["last_week_end"] < "2025-12-29" for v in seen["versions"])


def test_promote_then_go_back(client: TestClient, headers: Headers) -> None:
    admin = headers["admin"]
    assert promote(client, admin, LIGHTGBM)[0] == 201
    seen = client.get("/api/v1/models", headers=admin).json()
    assert seen["champion"] == LIGHTGBM
    assert promote(client, admin, FOREST)[0] == 409  # the screen was out of date
    code, why = promote(client, admin, FOREST, seen_champion=LIGHTGBM)
    assert (code, why) == (409, "The gate is not passed.")  # worse than the new champion
    assert promote(client, admin, FOREST, seen_champion=LIGHTGBM, rollback=True)[0] == 201
    seen = client.get("/api/v1/models", headers=admin).json()
    assert [e["action"] for e in seen["events"]] == ["ROLLED_BACK", "PROMOTED", "REGISTERED"]
    log = client.get("/api/v1/audit", headers=admin).json()["events"]
    assert [e["action"] for e in log[:2]] == ["roll back model", "promote model"]


def test_refusals(client: TestClient, headers: Headers) -> None:
    admin = headers["admin"]
    assert promote(client, admin, ENSEMBLE) == (409, "The gate is not passed.")
    assert promote(client, admin, FOREST)[0] == 409  # already the champion
    assert promote(client, admin, "no-such-model")[0] == 409
    assert promote(client, admin, LIGHTGBM, note="  ")[0] == 422
    code, why = promote(client, admin, LIGHTGBM, rollback=True)
    assert (code, why) == (409, "This model has never been the champion.")


def test_a_waiting_bulletin_stops_promotion(client: TestClient, headers: Headers) -> None:
    admin = headers["admin"]
    sent = client.post(
        "/api/v1/admin/ingest/upload",
        data={"reporting_week": "2026-W20"},
        files={"pdf_file": ("x.pdf", b"%PDF-1.4 " + uuid.uuid4().bytes, "application/pdf")},
        headers=admin,
    ).json()
    assert client.get("/api/v1/models", headers=admin).json()["open_bulletins"] == 1
    assert promote(client, admin, LIGHTGBM)[0] == 409
    decision = {"decision": "FLAGGED", "note": "Damaged file."}
    client.post(f"/api/v1/uploads/{sent['document_id']}/review", json=decision, headers=admin)
    assert promote(client, admin, LIGHTGBM)[0] == 201


def test_only_the_admin(
    client: TestClient, headers: Headers, owner: psycopg.Connection[Any]
) -> None:
    expected = {"anon": 401, "citizen": 403, "phi": 403, "moh_officer": 403, "rdhs": 403}
    for role, code in expected.items():
        assert client.get("/api/v1/models", headers=headers[role]).status_code == code
        assert promote(client, headers[role], LIGHTGBM)[0] == code
    # With the API skipped: an officer cannot call the function, and nobody writes the tables.
    for username, role in (("moh.colombo.1", "moh_officer"), ("admin", "admin")):
        claims = {"sub": user_id(owner, username), "app_role": role}
        statements = [
            "insert into demo.model_events (model_id, action, note)"
            " values ('sarima', 'PROMOTED', 'x')",
            "update demo.model_versions set wis = 0",
        ]
        if role != "admin":
            statements.append(f"select demo.change_champion('{LIGHTGBM}', '{FOREST}', 'x', false)")
        for statement in statements:
            with pytest.raises(psycopg.errors.InsufficientPrivilege), owner.transaction():
                as_role(owner, claims)
                owner.execute(statement)


def test_loading_again_keeps_the_champion(
    client: TestClient, headers: Headers, owner: psycopg.Connection[Any]
) -> None:
    assert promote(client, headers["admin"], LIGHTGBM)[0] == 201
    registry.load(owner)
    row = owner.execute("select demo.champion()").fetchone()
    assert row is not None and row[0] == LIGHTGBM

"""The offline map endpoints: behind the gate, described, and resumable."""

from __future__ import annotations

import dataclasses
import hashlib
import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from conftest import basic, sign_in
from fastapi.testclient import TestClient

from epinet_api import basemap
from epinet_api.config import Settings
from epinet_api.main import create_app

FAKE = bytes(range(256)) * 40  # 10 240 bytes standing in for the map


@pytest.fixture(scope="module")
def with_map(settings: Settings, tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    folder: Path = tmp_path_factory.mktemp("basemap")
    tiles = folder / "sri-lanka.pmtiles"
    tiles.write_bytes(FAKE)
    info = {"name": "sri-lanka", "build": "20261226", "max_zoom": 14, "bytes": len(FAKE),
            "sha256": basemap.sha256(tiles), "attribution": basemap.ATTRIBUTION}  # fmt: skip
    (folder / "sri-lanka.json").write_text(json.dumps(info), encoding="utf-8")
    app = create_app(dataclasses.replace(settings, basemap_dir=str(folder)))
    with TestClient(app) as c:
        yield c


def test_no_map_is_a_clear_404(client: TestClient) -> None:
    r = client.get("/api/v1/basemap", headers=basic())
    assert r.status_code == 404
    assert "epinet-api basemap" in r.json()["detail"]


def test_needs_the_gate(with_map: TestClient) -> None:
    assert with_map.get("/api/v1/basemap").status_code == 401
    assert with_map.get("/api/v1/basemap/sri-lanka.pmtiles").status_code == 401


def test_phone_reads_the_description_and_file(with_map: TestClient) -> None:
    phi = sign_in(with_map, "phi.colombo.1a")
    about = with_map.get("/api/v1/basemap", headers=phi).json()
    assert about["bytes"] == len(FAKE)
    assert about["url"] == "/api/v1/basemap/sri-lanka.pmtiles"
    assert "OpenStreetMap" in about["attribution"]
    r = with_map.get(about["url"], headers=phi)
    assert r.status_code == 200
    assert r.content == FAKE
    assert r.headers["accept-ranges"] == "bytes"
    assert hashlib.sha256(r.content).hexdigest() == about["sha256"]


def test_a_broken_download_resumes(with_map: TestClient) -> None:
    phi = sign_in(with_map, "phi.colombo.1a")
    r = with_map.get("/api/v1/basemap/sri-lanka.pmtiles", headers={**phi, "Range": "bytes=4000-"})
    assert r.status_code == 206
    assert r.content == FAKE[4000:]

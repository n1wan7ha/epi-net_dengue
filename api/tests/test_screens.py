"""The demo screens are served at /demo/, behind the same gate as the API."""

from __future__ import annotations

import dataclasses
from pathlib import Path

from conftest import basic
from fastapi.testclient import TestClient

from epinet_api.config import Settings
from epinet_api.main import create_app


def test_screens_need_the_demo_password(settings: Settings, tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<p>DEMO</p>", encoding="utf-8")
    with TestClient(create_app(dataclasses.replace(settings, web_dir=str(tmp_path)))) as c:
        locked = c.get("/demo/")
        assert locked.status_code == 401
        assert locked.headers["www-authenticate"].startswith("Basic")
        page = c.get("/demo/", headers=basic())
        assert page.status_code == 200
        assert "DEMO" in page.text
        assert page.headers["x-robots-tag"] == "noindex, nofollow"

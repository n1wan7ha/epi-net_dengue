"""The mock data looks like a real place: reports are on land."""

from __future__ import annotations

import json
from typing import Any

import psycopg

from epinet_api import mock, water


def test_the_water_file_is_small_and_credited() -> None:
    collection = json.loads(mock.WATER.read_text(encoding="utf-8"))
    assert collection["attribution"] == water.ATTRIBUTION
    assert len(collection["features"]) > 1000  # lagoons, reservoirs, tanks and some sea
    assert mock.WATER.stat().st_size < 2_000_000


def test_no_mock_report_is_in_water(owner: psycopg.Connection[Any]) -> None:
    with owner.transaction():
        mock.load_water(owner, mock.WATER)  # dropped when this transaction ends
        found = owner.execute(
            """select count(*), count(*) filter (where exists (
                   select 1 from mock_water w where st_intersects(w.geom, r.geom)))
               from demo.reports r"""
        ).fetchone()
    assert found is not None
    reports, wet = found
    assert reports > 100
    assert wet == 0

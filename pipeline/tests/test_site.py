from collections.abc import Callable
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from epinet import baselines, live, site, vintages
from epinet.features import POPULATION
from epinet.reference import districts
from epinet.scoring import QUANTILES
from epinet.vintages import DISTRICTS, Delay

WEDNESDAY = datetime(2026, 6, 17, tzinfo=UTC)


def test_the_site_file_holds_forecasts_in_cases_and_no_later_counts(
    processed: Path, tmp_path: Path
) -> None:
    data = vintages.load(processed, Delay.REAL)
    origin = live.latest_origin(data, WEDNESDAY)
    forecasts = live.make(baselines.Persistence(), data, origin)
    path = tmp_path / "forecast.csv"
    live.write(path, forecasts, data, WEDNESDAY)
    rows = site.read_forecast(path)

    content = site.build(data, rows)
    assert len(content["districts"]) == len(DISTRICTS)
    issued = data.calendar.issue_time(origin)
    newest = data.known_at(issued).newest_week
    assert content["newest_official_week_end"] == data.calendar.days(newest)[1].isoformat()

    colombo = content["districts"][0]
    assert colombo["name"]["en"] == "Colombo"
    # Official counts are 2026 bulletins only, and stop where the forecast starts.
    assert colombo["official"][0]["week_end"] > "2025-12-29"
    assert colombo["official"][-1]["week_end"] == content["newest_official_week_end"]
    assert colombo["forecast"][0]["week_end"] > content["newest_official_week_end"]
    first = next(r for r in rows if r["district"] == "Colombo" and r["step"] == "1")
    assert colombo["forecast"][0]["cases"][3] == pytest.approx(
        float(first["q0.5"]) * POPULATION[0] / 100_000, abs=0.05
    )
    chances = [f["outbreak_chance"] for d in content["districts"] for f in d["forecast"]]
    assert all(c is None or 0 <= c <= 1 for c in chances)
    usual = [f["usual"] for d in content["districts"] for f in d["forecast"]]
    assert all(u is None or u >= 5 for u in usual)  # never below the 5-case minimum

    # IFRC's district trigger (1.5 times the usual mean) is never under 5 cases.
    for d in content["districts"]:
        assert d["ifrc_newest_line"] is None or d["ifrc_newest_line"] >= 5
        for f in d["forecast"]:
            assert f["ifrc_line"] is None or f["ifrc_line"] >= 5
            assert f["ifrc_chance"] is None or 0 <= f["ifrc_chance"] <= 1

    assert site.problems(content) == []

    out = tmp_path / "site" / "latest.json"
    site.write(out, content)
    assert out.read_text(encoding="utf-8").startswith('{"schema":1')


def good_file() -> dict[str, Any]:
    week = {"step": 1, "week_start": "2026-06-15", "week_end": "2026-06-21"}
    week |= {"cases": [float(q) for q in QUANTILES], "outbreak_chance": 0.4}
    after = week | {"step": 2, "week_start": "2026-06-22", "week_end": "2026-06-28"}
    return {
        "issued": "2026-06-16T06:30:00+00:00",
        "newest_official_week_end": "2026-06-14",
        "districts": [
            {
                "code": info.code,
                "name": {"en": info.name},
                "official": [{"week_end": "2026-06-14", "cases": 3}],
                "forecast": [deepcopy(week), deepcopy(after)],
            }
            for info in districts().values()
        ],
    }


BREAKS: dict[str, Callable[[dict[str, Any]], object]] = {
    "25 districts": lambda c: c["districts"].pop(),
    "same forecast weeks": lambda c: c["districts"][3]["forecast"].pop(),
    "ends after the forecast": lambda c: c.update(issued="2026-06-10T06:30:00+00:00"),
    "count is below zero": lambda c: c["districts"][0]["official"][0].update(cases=-1),
    "do not end at the newest": lambda c: c["districts"][0]["official"][0].update(
        week_end="2026-06-07"
    ),
    "does not follow": lambda c: c["districts"][0]["forecast"][1].update(week_start="2026-06-23"),
    "value is missing": lambda c: c["districts"][0]["forecast"][0]["cases"].pop(),
    "out of order": lambda c: c["districts"][0]["forecast"][0]["cases"].reverse(),
    "between 0 and 1": lambda c: c["districts"][0]["forecast"][0].update(outbreak_chance=1.2),
}


@pytest.mark.parametrize("expected", BREAKS)
def test_a_damaged_site_file_is_not_published(expected: str) -> None:
    content = good_file()
    assert site.problems(content) == []
    BREAKS[expected](content)
    assert any(expected in line for line in site.problems(content))

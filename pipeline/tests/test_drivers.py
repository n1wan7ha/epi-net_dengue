import csv
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from epinet import drivers, explain, forest, live, site, vintages
from epinet.vintages import DISTRICTS, Data, Delay

TUESDAY = datetime(2026, 6, 16, 6, 30, tzinfo=UTC)
WEDNESDAY = datetime(2026, 6, 17, tzinfo=UTC)


@pytest.fixture(scope="module")
def real(processed: Path) -> Data:
    return vintages.load(processed, Delay.REAL)


@pytest.fixture(scope="module")
def short() -> Iterator[None]:
    """The test data is too short for the 40-week warm-up; drivers reads the same value."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(forest.Forest, "warmup_weeks", 2)
        yield


@pytest.fixture(scope="module")
def rows(real: Data, short: None, tmp_path_factory: pytest.TempPathFactory) -> list[dict[str, str]]:
    """A forecast file from a real live run of the main model."""
    origin = live.latest_origin(real, WEDNESDAY)
    forecasts = live.make(forest.Forest(5, "third"), real, origin)
    path = live.path_for(tmp_path_factory.mktemp("live"), real, origin)
    live.write(path, forecasts, real, WEDNESDAY)
    return site.read_forecast(path)


def test_the_refit_date_follows_the_live_replay(real: Data) -> None:
    origin = live.latest_origin(real, WEDNESDAY)
    fitted = drivers.fitted_at(real, origin)
    # The replay starts 47 weeks back and refits every 4 weeks: last at 44, 3 weeks back.
    assert fitted == real.calendar.issue_time(origin - 3)


def test_a_short_replay_refits_one_week_back(real: Data, short: None) -> None:
    origin = live.latest_origin(real, WEDNESDAY)
    # 9 weeks back (7 steps + 2), refits at 0, 4 and 8: one week before the origin.
    assert drivers.fitted_at(real, origin) == real.calendar.issue_time(origin - 1)


def test_drivers_explain_the_live_forest(
    real: Data, short: None, rows: list[dict[str, str]]
) -> None:
    """The medians must match the live file, so it is the same forest."""
    content = drivers.build(real, rows)  # raises if the medians differ
    assert content["issued"] == TUESDAY.isoformat()
    assert [s["step"] for s in content["steps"]] == list(range(1, 8))
    for step in content["steps"]:
        assert [d["district"] for d in step["districts"]] == list(DISTRICTS)
        assert step["districts"][0]["code"] == "LKA.001.001"  # Colombo
        for d in step["districts"]:
            assert set(d["groups"]) <= set(explain.GROUPS)
            total = sum(d["groups"].values()) + step["expected"]
            assert total == pytest.approx(d["predicted"], abs=5e-4)  # rounded to 4 places
            assert set(d["filled"]) <= set(d["groups"])


def test_a_changed_forecast_is_refused(real: Data, short: None, rows: list[dict[str, str]]) -> None:
    changed = [dict(r) for r in rows]
    for column in drivers.QUANTILE_COLUMNS:
        changed[0][column] = str(float(changed[0][column]) + 1)
    with pytest.raises(RuntimeError, match="Not the live forest"):
        drivers.build(real, changed)


def test_only_the_main_model_is_explained(real: Data, tmp_path: Path) -> None:
    path = tmp_path / "f.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, ["issued", "model", "version", "step", "district"])
        writer.writeheader()
        writer.writerow(
            {
                "issued": TUESDAY.isoformat(),
                "model": "seasonal-naive",
                "version": 1,
                "step": 1,
                "district": DISTRICTS[0],
            }
        )
    with pytest.raises(ValueError, match="forest"):
        drivers.build(real, site.read_forecast(path))

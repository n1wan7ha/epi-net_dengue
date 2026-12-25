import csv
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest

from epinet import baselines, live, scoring, vintages
from epinet.vintages import DISTRICTS, Data, Delay, Floats

# Bulletin 24 (week ending Sunday 14 June 2026) is uploaded on Friday 19 June.
TUESDAY = datetime(2026, 6, 16, 6, 30, tzinfo=UTC)
WEDNESDAY = datetime(2026, 6, 17, tzinfo=UTC)
SATURDAY = datetime(2026, 6, 20, tzinfo=UTC)


@pytest.fixture(scope="module")
def real(processed: Path) -> Data:
    return vintages.load(processed, Delay.REAL)


def test_the_newest_issue_time_that_has_passed(real: Data) -> None:
    origin = live.latest_origin(real, WEDNESDAY)
    assert real.calendar.issue_time(origin) == TUESDAY
    assert live.latest_origin(real, TUESDAY) == origin
    assert live.latest_origin(real, datetime(2026, 6, 23, 6, 29, tzinfo=UTC)) == origin
    assert live.latest_origin(real, datetime(2026, 6, 23, 6, 30, tzinfo=UTC)) == origin + 1


def test_a_week_is_too_late_once_its_first_target_is_published(real: Data) -> None:
    origin = live.latest_origin(real, WEDNESDAY)
    assert live.first_target(real, origin) == origin  # the newest bulletin is a week behind
    assert not live.too_late(real, origin, WEDNESDAY)
    assert live.too_late(real, origin, SATURDAY)


class Counting:
    """Records the issue weeks it was asked for."""

    name = "counting"
    warmup_weeks = 3

    def __init__(self) -> None:
        self.seen: list[datetime] = []

    def forecast(self, past: Data, when: datetime, steps: Sequence[int]) -> Floats:
        self.seen.append(when)
        return np.ones((len(steps), len(DISTRICTS), len(scoring.QUANTILES)))


def test_the_warm_up_is_replayed_and_only_the_newest_week_kept(real: Data) -> None:
    model = Counting()
    origin = live.latest_origin(real, WEDNESDAY)
    forecasts = live.make(model, real, origin)
    assert len(model.seen) == 7 + 3 + 1
    assert set(forecasts.origin.tolist()) == {origin}
    assert len(forecasts.step) == 7 * len(DISTRICTS)


def test_a_published_forecast_is_never_replaced(real: Data, tmp_path: Path) -> None:
    origin = live.latest_origin(real, WEDNESDAY)
    forecasts = live.make(baselines.Persistence(), real, origin)
    path = live.path_for(tmp_path, real, origin)
    assert path.name == "2026-06-16.csv"
    live.write(path, forecasts, real, WEDNESDAY)
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 7 * len(DISTRICTS)
    assert rows[0]["model"] == live.MODEL
    assert rows[0]["issued"] == TUESDAY.isoformat()
    assert rows[0]["target_week_end"] == "2026-06-14"
    assert "truth" not in rows[0]
    with pytest.raises(FileExistsError):
        live.write(path, forecasts, real, SATURDAY)


def test_missed_weeks_are_listed_once(real: Data, tmp_path: Path) -> None:
    origin = live.latest_origin(real, WEDNESDAY)
    assert live.gaps(tmp_path, real, origin) == []  # nothing published yet
    assert live.due(tmp_path, real, origin)
    (tmp_path / "2026-06-02.csv").write_text("", encoding="utf-8")
    assert live.gaps(tmp_path, real, origin) == [origin - 1]
    assert live.record_missed(tmp_path, real, origin - 1, "not made in time")
    assert not live.record_missed(tmp_path, real, origin - 1, "not made in time")
    assert live.gaps(tmp_path, real, origin) == []
    live.record_missed(tmp_path, real, origin, "first target week already published")
    assert not live.due(tmp_path, real, origin)

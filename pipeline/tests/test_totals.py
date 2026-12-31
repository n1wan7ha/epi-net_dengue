import math
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pytest

from epinet import forest, totals, vintages
from epinet.vintages import Delay

WEEKS = [date(2021, 5, 7) + timedelta(weeks=i) for i in range(4)]  # inside May 2021
MAY = date(2021, 5, 1)


def test_a_week_is_shared_over_its_days() -> None:
    result = totals.weekly_by_month([(date(2021, 5, 2), "Colombo", 70.0)])
    assert result[MAY, "Colombo"] == pytest.approx(20)
    assert result[date(2021, 4, 1), totals.NATIONAL] == pytest.approx(50)


def test_a_cut_week_is_masked_and_a_good_one_is_not() -> None:
    history = [
        (end, "Colombo", c) for end, c in zip(WEEKS, (300.0, 30.0, 310.0, 290.0), strict=True)
    ]
    official = {(MAY, "Colombo"): 1300.0, (MAY, totals.NATIONAL): 1300.0}
    result = totals.adjustments(history, official, "masked")
    assert list(result) == [(WEEKS[1], "Colombo")]
    assert math.isnan(result[WEEKS[1], "Colombo"])


def test_a_broken_month_is_masked_everywhere() -> None:
    history = [(end, d, 10.0) for end in WEEKS for d in ("Colombo", "Kandy")]
    official = {(MAY, totals.NATIONAL): 500.0}
    assert len(totals.adjustments(history, official, "masked")) == 8


def test_scaling_uses_the_district_then_the_country() -> None:
    history = [(end, d, 100.0) for end in WEEKS for d in ("Colombo", "Kandy")]
    official = {(MAY, "Colombo"): 1200.0, (MAY, totals.NATIONAL): 1600.0}
    result = totals.adjustments(history, official, "scaled")
    assert result[WEEKS[0], "Colombo"] == pytest.approx(1205 / 405)
    assert result[WEEKS[0], "Kandy"] == pytest.approx(1605 / 805)


def test_weeks_from_2024_are_never_changed() -> None:
    history = [(date(2024, 1, 12), "Colombo", 1.0)]
    official = {(date(2024, 1, 1), totals.NATIONAL): 1000.0}
    assert not totals.adjustments(history, official, "masked")
    assert not totals.adjustments(history, official, "scaled")


def test_load_applies_the_factors(processed: Path) -> None:
    usual = vintages.load(processed, Delay.TWO_MISSING)
    ends = [usual.calendar.days(week)[1] for week in (10, 11)]
    adjust = {(ends[0], "Gampaha"): 3.0, (ends[1], "Gampaha"): math.nan}
    changed = vintages.load(processed, Delay.TWO_MISSING, adjust=adjust)
    assert changed.truth[10, "Gampaha"].cases == 3 * usual.truth[10, "Gampaha"].cases
    assert (11, "Gampaha") not in changed.truth
    seen = changed.known_at(changed.calendar.issue_time(40)).cases
    before = usual.known_at(usual.calendar.issue_time(40)).cases
    assert np.isnan(seen[11]).sum() == 1
    assert (seen[12:] == before[12:]).all()


def test_calibration_skips_weeks_without_a_forecast(processed: Path) -> None:
    data = vintages.load(processed, Delay.TWO_MISSING)
    empty = np.full((len(vintages.DISTRICTS), 7), np.nan)
    past = forest.Past([20, 21], [empty, np.zeros_like(empty)])
    _, truth = past.finished(data, 10)
    assert np.isnan(truth[0]).all()
    assert np.isfinite(truth[1]).all()

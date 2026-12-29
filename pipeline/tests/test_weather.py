from datetime import UTC, date, datetime, timedelta

import numpy as np
import pytest

from epinet import weather
from epinet.vintages import CLIMATE, DISTRICTS, Climate

FIRST = date(2006, 1, 1)
MADE = datetime(2026, 12, 29, tzinfo=UTC)


def climate(last: date) -> Climate:
    """Rain is 1 mm a day before 2026 and 3 mm a day in 2026; temperature 27, then 28."""
    days = [FIRST + timedelta(days=i) for i in range((last - FIRST).days + 1)]
    values = np.full((len(days), len(DISTRICTS), len(CLIMATE)), np.nan)
    new = np.array([day.year == 2026 for day in days])
    values[:, :, weather.RAIN] = np.where(new, 3.0, 1.0)[:, None]
    values[:, :, weather.TEMPERATURE] = np.where(new, 28.0, 27.0)[:, None]
    return Climate(FIRST, values)


def test_weeks_are_full_and_stand_beside_the_usual_years() -> None:
    content = weather.build(climate(date(2026, 12, 22)), MADE)  # a Tuesday
    ends = content["week_ends"]
    assert len(ends) == weather.WEEKS
    assert ends[-1] == "2026-12-20"  # the last Sunday with data
    assert all(date.fromisoformat(end).weekday() == 6 for end in ends)
    assert len(content["districts"]) == len(DISTRICTS)
    colombo = content["districts"][0]
    assert colombo["rain_mm"] == [21.0] * weather.WEEKS
    assert colombo["rain_usual_mm"] == [7.0] * weather.WEEKS  # 2026 is not in its own average
    assert colombo["temp_c"][0] == 28.0
    assert colombo["temp_usual_c"][0] == 27.0


def test_days_not_yet_published_are_left_out() -> None:
    late = climate(date(2026, 12, 31))
    late.values[-12:] = np.nan  # nothing after 19 December
    assert weather.build(late, MADE)["week_ends"][-1] == "2026-12-13"


def test_a_gap_inside_the_weeks_is_an_error() -> None:
    broken = climate(date(2026, 12, 22))
    broken.values[broken.day(date(2026, 11, 4)), 3, weather.RAIN] = np.nan
    with pytest.raises(ValueError, match="2026-11-08"):
        weather.build(broken, MADE)


def test_29_february_and_the_first_january() -> None:
    assert weather._same_day(date(2028, 2, 29), 2025) == date(2025, 2, 28)
    usual = weather._usual(climate(date(2026, 1, 31)), date(2026, 1, 4))
    assert usual[0, 0] == pytest.approx(7.0)

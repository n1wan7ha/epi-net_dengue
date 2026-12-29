"""Recent weekly rain and temperature for the public web app, beside a usual year.

Both come from ERA5-Land, which is about 9 days late. The usual value of a week is
the mean of the same seven calendar days in the 20 years 2006 to 2025. This file is
only for showing the weather: no model reads it, and it holds no dengue counts.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

import numpy as np

from epinet.reference import districts
from epinet.vintages import CLIMATE, DISTRICTS, Climate, Floats

SCHEMA = 1
WEEKS = 26
USUAL_YEARS = (2006, 2025)
RAIN = CLIMATE.index("rain_era5_mm")
TEMPERATURE = CLIMATE.index("temp_mean_c")
SUNDAY = 6


def _week(climate: Climate, end: date) -> Floats | None:
    """Rain total and mean temperature by district for the 7 days to this date."""
    last = climate.day(end)
    if last < 6 or last >= len(climate.values):
        return None
    days = climate.values[last - 6 : last + 1]
    return np.column_stack([days[:, :, RAIN].sum(axis=0), days[:, :, TEMPERATURE].mean(axis=0)])


def _same_day(day: date, year: int) -> date:
    """This day in another year; 29 February becomes 28 February."""
    try:
        return day.replace(year=year)
    except ValueError:
        return day.replace(year=year, day=28)


def _usual(climate: Climate, end: date) -> Floats:
    first, last = USUAL_YEARS
    weeks = [_week(climate, _same_day(end, year)) for year in range(first, last + 1)]
    # The first days of January 2006 have no full week before them.
    return np.asarray(np.mean([w for w in weeks if w is not None], axis=0))


def build(climate: Climate, made: datetime | None = None) -> dict[str, Any]:
    """The newest full Monday-Sunday weeks, with the usual values beside them."""
    known = np.isfinite(climate.values[:, :, [RAIN, TEMPERATURE]]).all(axis=(1, 2))
    newest = climate.first_day + timedelta(days=int(np.flatnonzero(known)[-1]))
    newest -= timedelta(days=(newest.weekday() - SUNDAY) % 7)
    ends = [newest - timedelta(weeks=k) for k in reversed(range(WEEKS))]
    seen = []
    for end in ends:
        week = _week(climate, end)
        if week is None or not np.isfinite(week).all():
            raise ValueError(f"Weather is missing in the week to {end}")
        seen.append(week)
    values = np.array(seen)  # week x district x (rain, temperature)
    usual = np.array([_usual(climate, end) for end in ends])

    def column(table: Floats, d: int, variable: int) -> list[float]:
        return [round(float(v), 1) for v in table[:, d, variable]]

    return {
        "schema": SCHEMA,
        "made": (made or datetime.now(UTC)).isoformat(timespec="seconds"),
        "source": "ERA5-Land, Copernicus Climate Change Service",
        "usual_years": list(USUAL_YEARS),
        "week_ends": [end.isoformat() for end in ends],
        "districts": [
            {
                "code": districts()[name].code,
                "rain_mm": column(values, d, 0),
                "rain_usual_mm": column(usual, d, 0),
                "temp_c": column(values, d, 1),
                "temp_usual_c": column(usual, d, 1),
            }
            for d, name in enumerate(DISTRICTS)
        ],
    }

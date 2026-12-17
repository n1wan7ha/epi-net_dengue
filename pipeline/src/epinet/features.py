"""Build model inputs for one issue time, from what was known then and nothing else.

The list of features is fixed in docs/analysis-plan.md, section 5.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta

import numpy as np

from epinet.reference import districts
from epinet.vintages import (
    DISTRICTS,
    CaseValue,
    Climate,
    Data,
    Floats,
    Known,
    Truth,
    index_available,
)

CASE_LAGS = (0, 1, 2, 3, 4, 8, 12, 52)
NEIGHBOUR_LAGS = (0, 1, 2)
CLIMATE_BLOCKS = 12
BASE_WEEKS = 4
# The newest CHIRPS month can be up to 91 days old, so this block is always published.
CHIRPS_DAYS = (92, 119)
NEWEST_CLIMATE_DAYS = 10  # the ERA5-Land delay

POPULATION = np.array([districts()[name].population_2024 for name in DISTRICTS], dtype=float)
DENSITY = np.array(
    [districts()[name].population_2024 / districts()[name].area_km2 for name in DISTRICTS]
)
_NEIGHBOURS = np.array(
    [[other in districts()[name].neighbours for other in DISTRICTS] for name in DISTRICTS],
    dtype=float,
)

CASE_NAMES = tuple(f"log_rate_lag{k}" for k in CASE_LAGS)
NEIGHBOUR_NAMES = tuple(f"neighbour_log_rate_lag{k}" for k in NEIGHBOUR_LAGS)
CLIMATE_NAMES = (
    *(
        f"{name}_block{j}"
        for name in ("rain_era5", "temperature", "humidity")
        for j in range(CLIMATE_BLOCKS)
    ),
    "rain_chirps_old",
)
NAMES = (
    *CASE_NAMES,
    *NEIGHBOUR_NAMES,
    *CLIMATE_NAMES,
    "log_density",
    "season_sin",
    "season_cos",
)
# Only for the extra test of ocean indices. The main model does not use them.
INDEX_NAMES = ("nino34", "nino34_3_months_before", "dipole")


def rate(cases: Floats) -> Floats:
    """Cases per 100,000 people. The last axis is the district."""
    per_100k: Floats = cases / POPULATION * 100_000
    return per_100k


@dataclass(frozen=True)
class Snapshot:
    """The inputs for every district at one issue time. Rows follow DISTRICTS."""

    issued: datetime
    newest_week: int
    inputs: Floats  # every feature except the season, which depends on the target week
    base: Floats  # mean log(1 + rate) over the newest visible weeks
    indices: Floats  # follows INDEX_NAMES, the same for every district


def snapshot(known: Known) -> Snapshot:
    rates = rate(known.cases)
    newest = known.newest_week

    def back(values: Floats, weeks: int) -> Floats:
        return values[newest - weeks] if weeks <= newest else np.full(len(DISTRICTS), np.nan)

    log_rates = np.log1p(rates)
    neighbours = rates @ _NEIGHBOURS.T / _NEIGHBOURS.sum(axis=1)
    columns = [back(log_rates, k) for k in CASE_LAGS]
    columns += [np.log1p(back(neighbours, k)) for k in NEIGHBOUR_LAGS]
    columns += _climate_columns(known.climate, known.issued)
    columns.append(np.log(DENSITY))
    base = np.mean([back(log_rates, k) for k in range(BASE_WEEKS)], axis=0)
    return Snapshot(known.issued, newest, np.column_stack(columns), base, _index_values(known))


def _index_values(known: Known) -> Floats:
    def newest(name: str, months_before: int = 0) -> float:
        months = sorted(month for other, month in known.indices if other == name)
        if not months:
            return math.nan
        number = months[-1].year * 12 + months[-1].month - 1 - months_before
        month = date(number // 12, number % 12 + 1, 1)
        return known.indices.get((name, month), math.nan)

    return np.array([newest("nino34"), newest("nino34", 3), newest("dipole")])


def _climate_columns(climate: Climate, issued: datetime) -> list[Floats]:
    """Seven-day blocks counted back from the issue day, newest first."""

    def days_before(nearest: int, furthest: int, variable: int) -> Floats:
        last = climate.day(issued.date() - timedelta(days=nearest))
        first = climate.day(issued.date() - timedelta(days=furthest))
        if first < 0 or last >= len(climate.values):
            return np.full((1, len(DISTRICTS)), np.nan)
        return climate.values[first : last + 1, :, variable]

    starts = [NEWEST_CLIMATE_DAYS + 7 * j for j in range(CLIMATE_BLOCKS)]
    rain = [days_before(s, s + 6, 0).sum(axis=0) for s in starts]
    temperature = [days_before(s, s + 6, 1).mean(axis=0) for s in starts]
    humidity = [days_before(s, s + 6, 2).mean(axis=0) for s in starts]
    return [*rain, *temperature, *humidity, days_before(*CHIRPS_DAYS, 3).sum(axis=0)]


@dataclass(frozen=True)
class Rows:
    """Training or test rows for one step. Targets are NaN where no trusted value exists."""

    inputs: Floats
    target: Floats  # growth: log(1 + rate) in the target week minus the base
    base: Floats
    true_rate: Floats
    target_week: np.ndarray[tuple[int], np.dtype[np.int64]]
    district: np.ndarray[tuple[int], np.dtype[np.int64]]
    target_known: np.ndarray[tuple[int], np.dtype[np.datetime64]]

    def trainable(self, when: datetime) -> Rows:
        """Keep rows whose outcome had been published by this time."""
        keep = np.isfinite(self.target) & (self.target_known <= _stamp(when))
        return Rows(
            self.inputs[keep],
            self.target[keep],
            self.base[keep],
            self.true_rate[keep],
            self.target_week[keep],
            self.district[keep],
            self.target_known[keep],
        )


def _stamp(when: datetime) -> np.datetime64:
    return np.datetime64(when.replace(tzinfo=None), "s")


def snapshots(data: Data, origins: Iterable[int]) -> list[Snapshot]:
    """One snapshot per origin. An origin is the last finished week at issue time."""
    return [snapshot(data.known_at(data.calendar.issue_time(week))) for week in origins]


def rows_for_step(
    data: Data, built: list[Snapshot], step: int, *, with_indices: bool = False
) -> Rows:
    """Pair each snapshot with the week `step` weeks after its newest published week."""
    inputs, base, true, weeks, known = [], [], [], [], []
    for snap in built:
        week = snap.newest_week + step
        outcomes = [data.truth.get((week, name)) for name in DISTRICTS]
        true.append([o.cases if o else np.nan for o in outcomes])
        known.append([_stamp(o.available_at) if o else np.datetime64("NaT", "s") for o in outcomes])
        start, _ = data.calendar.days(week)
        angle = 2 * math.pi * (start + timedelta(days=3)).timetuple().tm_yday / 365.25
        season = np.tile([math.sin(angle), math.cos(angle)], (len(DISTRICTS), 1))
        extra = [np.tile(snap.indices, (len(DISTRICTS), 1))] if with_indices else []
        inputs.append(np.hstack([snap.inputs, season, *extra]))
        base.append(snap.base)
        weeks.append([week] * len(DISTRICTS))
    true_rate = rate(np.array(true, dtype=float))
    bases = np.array(base)
    return Rows(
        inputs=np.vstack(inputs),
        target=(np.log1p(true_rate) - bases).ravel(),
        base=bases.ravel(),
        true_rate=true_rate.ravel(),
        target_week=np.array(weeks, dtype=np.int64).ravel(),
        district=np.tile(np.arange(len(DISTRICTS)), len(built)),
        target_known=np.array(known, dtype="datetime64[s]").ravel(),
    )


def spoil_future(data: Data, when: datetime) -> Data:
    """Replace everything published after this time with nonsense.

    A snapshot must not change when this is done. If it does, the future leaked.
    """
    late = ~data.climate.available(when)
    climate = data.climate.values.copy()
    climate[np.broadcast_to(late[:, None, :], climate.shape)] = 9e6
    return replace(
        data,
        cases=tuple(_spoiled(v) if v.available_at > when else v for v in data.cases),
        truth={k: Truth(9e6, t.available_at) for k, t in data.truth.items()},
        climate=replace(data.climate, values=climate),
        indices={
            (name, month): value if index_available(name, month, when) else 9e6
            for (name, month), value in data.indices.items()
        },
    )


def _spoiled(value: CaseValue) -> CaseValue:
    return replace(value, cases=9e6)


def leaks(data: Data, origin: int) -> list[str]:
    """Name the features at this origin that depend on anything published later."""
    when = data.calendar.issue_time(origin)
    honest = snapshot(data.known_at(when))
    tested = snapshot(spoil_future(data, when).known_at(when))
    same = np.isclose(honest.inputs, tested.inputs, rtol=0, atol=0, equal_nan=True).all(axis=0)
    found = [name for name, ok in zip(NAMES, same, strict=False) if not ok]
    if not np.array_equal(honest.indices, tested.indices, equal_nan=True):
        found.append("ocean indices")
    if not np.array_equal(honest.base, tested.base, equal_nan=True):
        found.append("base")
    if honest.newest_week != tested.newest_week:
        found.append("newest week")
    return found

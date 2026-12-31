"""What was known when: case counts and climate with the time each became available.

Everything a forecast may use goes through `known_at`, which drops whatever was
published later. Rules are in docs/analysis-plan.md, section 4.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from pathlib import Path

import numpy as np
import numpy.typing as npt

from epinet.build_cases import FIRST_REAL_UPLOAD
from epinet.readers import Check
from epinet.reference import districts
from epinet.units import district_of

Floats = npt.NDArray[np.float64]

DISTRICTS = tuple(districts())
FIRST_BULLETIN_WEEK = date(2025, 12, 29)  # the history is used before this day
NOON_IN_SRI_LANKA = time(6, 30, tzinfo=UTC)
TUESDAY = 1
ERA5_DELAY = timedelta(days=10)
CHIRPS_DELAY = timedelta(days=60)  # after the end of the month
# After the end of the month. On 18 December 2026 the newest dipole value was July.
INDEX_DELAY = {"nino34": timedelta(days=10), "dipole": timedelta(days=150)}
CLIMATE = ("rain_era5_mm", "temp_mean_c", "humidity_pct", "rain_chirps_mm")


class Delay(StrEnum):
    """How publication times are set."""

    TWO_MISSING = "two newest weeks missing"  # primary
    ONE_MISSING = "newest week missing"
    REAL = "real upload times"  # real from 31 May 2026, newest week missing before that


class Calendar:
    """Numbers the weeks 0, 1, 2, ... across the change of source and calendar."""

    def __init__(self, weeks: Iterable[tuple[date, date]]) -> None:
        self._weeks = sorted(weeks)
        self._index = {end: i for i, (_, end) in enumerate(self._weeks)}

    def __len__(self) -> int:
        return len(self._weeks)

    def index(self, end: date) -> int:
        return self._index[end]

    def days(self, week: int) -> tuple[date, date]:
        """First and last day. Weeks after the data continue the last one."""
        if week < len(self._weeks):
            return self._weeks[week]
        start, end = self._weeks[-1]
        later = timedelta(weeks=week - len(self._weeks) + 1)
        return start + later, end + later

    def issue_time(self, week: int) -> datetime:
        """Noon on the first Tuesday after the week ends."""
        day = self.days(week)[1] + timedelta(days=1)
        day += timedelta(days=(TUESDAY - day.weekday()) % 7)
        return datetime.combine(day, NOON_IN_SRI_LANKA)


@dataclass(frozen=True)
class CaseValue:
    """One published version of one district's count for one week."""

    week: int
    district: str
    cases: float
    available_at: datetime
    report: int  # the week whose report printed this value


@dataclass(frozen=True)
class Truth:
    """The value a forecast is scored against, and when it became known."""

    cases: float
    available_at: datetime


@dataclass(frozen=True)
class Climate:
    """Daily values, as day x district x variable in the order of CLIMATE."""

    first_day: date
    values: Floats

    def day(self, when: date) -> int:
        return (when - self.first_day).days

    def available(self, when: datetime) -> npt.NDArray[np.bool_]:
        """Mark what had been published, as day x variable."""
        days = [self.first_day + timedelta(days=i) for i in range(len(self.values))]
        era5 = [day + ERA5_DELAY <= when.date() for day in days]
        chirps = [_month_end(day) + CHIRPS_DELAY <= when.date() for day in days]
        return np.array([era5, era5, era5, chirps]).T

    def known_at(self, when: datetime) -> Climate:
        values = self.values.copy()
        values[~np.broadcast_to(self.available(when)[:, None, :], values.shape)] = np.nan
        return replace(self, values=values)


@dataclass(frozen=True)
class Data:
    calendar: Calendar
    cases: tuple[CaseValue, ...]
    truth: dict[tuple[int, str], Truth]
    climate: Climate
    indices: dict[tuple[str, date], float]  # by name and first day of the month

    def as_of(self, when: datetime) -> Data:
        """A copy with everything published later removed. Models get only this."""
        return Data(
            self.calendar,
            tuple(value for value in self.cases if value.available_at <= when),
            {key: t for key, t in self.truth.items() if t.available_at <= when},
            self.climate.known_at(when),
            {
                (name, month): value
                for (name, month), value in self.indices.items()
                if index_available(name, month, when)
            },
        )

    def known_at(self, when: datetime) -> Known:
        """Return only what had been published by this time."""
        newest: dict[tuple[int, str], CaseValue] = {}
        for value in self.cases:
            if value.available_at > when:
                continue
            key = value.week, value.district
            if key not in newest or _order(value) > _order(newest[key]):
                newest[key] = value
        weeks = max((week for week, _ in newest), default=-1) + 1
        cases = np.full((weeks, len(DISTRICTS)), np.nan)
        for (week, district), value in newest.items():
            cases[week, DISTRICTS.index(district)] = value.cases
        indices = {
            (name, month): value
            for (name, month), value in self.indices.items()
            if index_available(name, month, when)
        }
        return Known(when, cases, self.climate.known_at(when), indices)


@dataclass(frozen=True)
class Known:
    """What a forecast issued at this time may use. Cases are week x district."""

    issued: datetime
    cases: Floats
    climate: Climate
    indices: dict[tuple[str, date], float]

    @property
    def newest_week(self) -> int:
        return len(self.cases) - 1


def _order(value: CaseValue) -> tuple[datetime, int]:
    return value.available_at, value.report


def index_available(name: str, month: date, when: datetime) -> bool:
    return _month_end(month) + INDEX_DELAY[name] <= when.date()


def _month_end(day: date) -> date:
    return (day.replace(day=1) + timedelta(days=31)).replace(day=1) - timedelta(days=1)


def load(
    processed: Path,
    delay: Delay,
    *,
    doubtful: bool = False,
    scale: dict[str, float] | None = None,
    adjust: dict[tuple[date, str], float] | None = None,
) -> Data:
    """Join the history, the bulletins and the climate under one delay rule.

    For the sensitivity checks only: `doubtful` keeps doubtful history values
    as true values, and `scale` multiplies each district's history.
    For the history experiment only: `adjust` multiplies single weeks, by week
    end and district, and NaN makes a week missing.
    """
    history = [
        row
        for row in _rows(processed / "history_weekly.csv")
        if date.fromisoformat(row["week_end"]) < FIRST_BULLETIN_WEEK
    ]
    bulletins = [
        row
        for row in _rows(processed / "weekly_cases.csv")
        if row["measure"] == "weekly" and date.fromisoformat(row["week_end"]) > FIRST_BULLETIN_WEEK
    ]
    weeks = {tuple(date.fromisoformat(r[k]) for k in ("week_start", "week_end")) for r in history}
    ends = {date.fromisoformat(row["week_end"]) for row in bulletins}
    weeks |= {(end - timedelta(days=6), end) for end in ends}
    calendar = Calendar([(start, end) for start, end in weeks])

    cases, truth = _from_history(
        history, calendar, delay, doubtful=doubtful, scale=scale, adjust=adjust or {}
    )
    newer_cases, newer_truth = _from_bulletins(bulletins, calendar, delay)
    cases += newer_cases
    truth |= newer_truth
    climate = load_climate(processed / "climate_daily.csv")
    indices = {
        (row["index"], date.fromisoformat(row["month"])): float(row["value"])
        for row in _rows(processed / "climate_indices.csv")
    }
    return Data(calendar, tuple(cases), truth, climate, indices)


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _assumed(calendar: Calendar, report: int, delay: Delay) -> datetime:
    return calendar.issue_time(report + (2 if delay is Delay.TWO_MISSING else 1))


def _by_district(units: dict[str, float]) -> dict[str, float]:
    """Add reporting units up to districts. A district needs all of its units."""
    parts: dict[str, list[float]] = defaultdict(list)
    for unit, cases in units.items():
        parts[district_of(unit)].append(cases)
    if "Ampara" in parts and len(parts["Ampara"]) < 2:
        del parts["Ampara"]
    return {district: sum(values) for district, values in parts.items()}


def _from_history(
    rows: list[dict[str, str]],
    calendar: Calendar,
    delay: Delay,
    *,
    doubtful: bool = False,
    scale: dict[str, float] | None = None,
    adjust: dict[tuple[date, str], float] | None = None,
) -> tuple[list[CaseValue], dict[tuple[int, str], Truth]]:
    units: dict[int, dict[str, float]] = defaultdict(dict)
    trusted: dict[int, dict[str, float]] = defaultdict(dict)
    for row in rows:
        week = calendar.index(date.fromisoformat(row["week_end"]))
        units[week][row["unit"]] = float(row["cases"])
        if doubtful or not row["doubt"]:
            trusted[week][row["unit"]] = float(row["cases"])

    cases: list[CaseValue] = []
    truth: dict[tuple[int, str], Truth] = {}

    def scaled(week: int, counts: dict[str, float]) -> dict[str, float]:
        totals = _by_district(counts)
        if scale:
            totals = {d: n * scale[d] for d, n in totals.items()}
        if adjust:
            end = calendar.days(week)[1]
            totals = {d: n * adjust.get((end, d), 1.0) for d, n in totals.items()}
        return totals

    for week, counts in units.items():
        known = _assumed(calendar, week, delay)
        # Features see the raw values: the doubt labels were made with later weeks.
        cases += [CaseValue(week, d, n, known, week) for d, n in scaled(week, counts).items()]
        settled = scaled(week, trusted.get(week, {}))
        truth.update({(week, d): Truth(n, known) for d, n in settled.items() if n == n})
    return cases, truth


def _from_bulletins(
    rows: list[dict[str, str]], calendar: Calendar, delay: Delay
) -> tuple[list[CaseValue], dict[tuple[int, str], Truth]]:
    files: dict[tuple[int, datetime, str], dict[int, dict[str, float]]] = defaultdict(
        lambda: defaultdict(dict)
    )
    failed: set[tuple[str, int]] = set()
    for row in rows:
        report = calendar.index(date.fromisoformat(row["report_week_end"]))
        week = calendar.index(date.fromisoformat(row["week_end"]))
        uploaded = datetime.fromisoformat(row["available_at"])
        files[report, uploaded, row["sha256"]][week][row["unit"]] = float(row["cases"])
        if row["check"] == Check.MISMATCH:
            failed.add((row["sha256"], week))

    cases: list[CaseValue] = []
    first: dict[tuple[int, int], tuple[dict[str, float], datetime, bool]] = {}
    for (report, uploaded, sha), printed in sorted(files.items()):
        real = delay is Delay.REAL and calendar.days(report)[1] >= FIRST_REAL_UPLOAD
        known = uploaded if real else _assumed(calendar, report, delay)
        for week, units in printed.items():
            is_first = (report, week) not in first
            counts = _by_district(units)
            if is_first:
                first[report, week] = counts, known, (sha, week) not in failed
            if is_first or real:  # an assumed time has no room for replaced files
                cases += [CaseValue(week, d, n, known, report) for d, n in counts.items()]

    truth: dict[tuple[int, str], Truth] = {}
    last = max((report for report, _ in first), default=-1)
    for week in {week for _, week in first}:
        if week == last:
            continue  # its revision has not been printed yet
        # Even the first value is final only once the next report was due.
        revision = first.get((week + 1, week))
        settled = revision[1] if revision else _assumed(calendar, week + 1, delay)
        for report in (week + 1, week):  # the first revision, else the first value
            counts, known, passed = first.get((report, week), ({}, settled, False))
            if passed:
                settled = max(settled, known)
                truth.update({(week, d): Truth(n, settled) for d, n in counts.items()})
                break
    return cases, truth


def load_climate(path: Path) -> Climate:
    rows = _rows(path)
    days = sorted({row["date"] for row in rows})
    position = {day: i for i, day in enumerate(days)}
    first, last = date.fromisoformat(days[0]), date.fromisoformat(days[-1])
    if (last - first).days + 1 != len(days):
        raise ValueError("The climate table skips days")
    values = np.full((len(days), len(DISTRICTS), len(CLIMATE)), np.nan)
    for row in rows:
        cell = position[row["date"]], DISTRICTS.index(row["district"])
        values[cell] = [float(row[name]) if row[name] else np.nan for name in CLIMATE]
    return Climate(first, values)

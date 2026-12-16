"""Load weekly dengue history for 2006-2026 from the denguedatahub package.

The numbers come from the Epidemiology Unit's Weekly Epidemiological Reports, not
from NDCU bulletins. The file is GPL-3, so it is downloaded from a fixed version
and never copied into this repository. Odd weeks are flagged, not corrected.
"""

from __future__ import annotations

import csv
import hashlib
import io
import math
import statistics
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

import httpx

from epinet.ingest.ndcu import save
from epinet.units import WEEKLY_UNITS, canonical

COMMIT = "6fd04ff513a5586b2338d02af759e06e3aa771d2"
SHA256 = "dfc21d7378486a7256554ffe6dc813cf634629717280eae533488e40408262b7"
URL = (
    f"https://raw.githubusercontent.com/thiyangt/denguedatahub/{COMMIT}"
    "/data-raw/srilanka_weekly_data.csv"
)
_SPELLING = {"Hambanthota": "Hambantota", "Kalmune": "Kalmunai"}


class HistoryError(RuntimeError):
    """The history file is not the version we checked."""


@dataclass(frozen=True)
class Week:
    start: date
    end: date
    cases: dict[str, int]

    @property
    def total(self) -> int:
        return sum(self.cases.values())


def download(client: httpx.Client, raw_dir: Path) -> Path:
    """Fetch the fixed version once, and check it is the file we studied."""
    target = raw_dir / f"{SHA256}.csv"
    if not target.exists():
        response = client.get(URL)
        response.raise_for_status()
        if hashlib.sha256(response.content).hexdigest() != SHA256:
            raise HistoryError("The downloaded history does not match its known hash")
        save(target, response.content)
    return target


def _day(text: str) -> date:
    # Older rows use month/day/year, newer rows use ISO dates.
    return datetime.strptime(text, "%m/%d/%Y").date() if "/" in text else date.fromisoformat(text)


def parse(text: str) -> list[Week]:
    weeks: dict[tuple[date, date], dict[str, int]] = defaultdict(dict)
    for row in csv.DictReader(io.StringIO(text, newline="")):
        unit = canonical(_SPELLING.get(row["district"], row["district"]))
        cases = weeks[_day(row["start.date"]), _day(row["end.date"])]
        if unit in cases:
            raise HistoryError(f"{unit} appears twice in the week of {row['start.date']}")
        cases[unit] = int(row["cases"])
    return [Week(start, end, cases) for (start, end), cases in sorted(weeks.items())]


def find_issues(weeks: list[Week]) -> list[tuple[date, str]]:
    """List weeks a person should look at."""
    issues: list[tuple[date, str]] = []
    for i, week in enumerate(weeks):
        if missing := [unit for unit in WEEKLY_UNITS if unit not in week.cases]:
            issues.append((week.start, f"missing {', '.join(missing)}"))
        if (days := (week.end - week.start).days + 1) != 7:
            issues.append((week.start, f"covers {days} days"))
        if i:
            gap = (week.start - weeks[i - 1].end).days - 1
            if gap:
                issues.append((week.start, f"{gap} day(s) between this week and the one before"))
            if week.cases == weeks[i - 1].cases:
                issues.append((week.start, "every value is the same as the week before"))
        if (usual := _odd_total(weeks, i)) is not None:
            issues.append((week.start, f"total {week.total}, nearby weeks about {usual:.0f}"))
    return issues


def _odd_total(weeks: list[Week], i: int) -> float | None:
    """Return the usual total nearby if this week's total is far from it."""
    around = [w.total for w in weeks[max(0, i - 2) : i] + weeks[i + 1 : i + 3]]
    if len(around) < 4:
        return None
    usual = statistics.median(around)
    far = usual >= 100 and not usual / 3 <= weeks[i].total <= usual * 2.5
    return usual if far else None


def _doubtful_zeros(weeks: list[Week], unit: str) -> dict[int, float]:
    """Find zeros, alone or in a run, between weeks with clearly more cases.

    The source seems to write 0 when a district's report is missing. A run is
    doubted if the 4 weeks before it and the 4 after it have a median of 10 or more.
    """
    values = [week.cases.get(unit) for week in weeks]
    found: dict[int, float] = {}
    i = 0
    while i < len(values):
        if values[i] != 0:
            i += 1
            continue
        end = i
        while end < len(values) and values[end] == 0:
            end += 1
        nearby = [v for v in values[max(0, i - 4) : i] + values[end : end + 4] if v is not None]
        if nearby and (usual := statistics.median(nearby)) >= 10:
            found.update(dict.fromkeys(range(i, end), usual))
        i = end
    return found


def find_doubts(weeks: list[Week]) -> dict[tuple[date, str], str]:
    """Label values that models should treat as missing. Nothing is changed.

    The check looks at later weeks too, so it may clean training targets but must
    not be used to build a feature for a forecast made at that time.
    """
    doubts: dict[tuple[date, str], str] = {}
    for unit in WEEKLY_UNITS:
        for i, usual in _doubtful_zeros(weeks, unit).items():
            doubts[weeks[i].start, unit] = f"zero, nearby weeks about {usual:.0f}"

    for i, week in enumerate(weeks):
        reason = ""
        if i and week.cases == weeks[i - 1].cases:
            reason = "copy of the week before"
        elif _odd_total(weeks, i) is not None:
            reason = "national total far from nearby weeks"
        else:
            # Swapped districts leave the total unchanged, so compare the pattern.
            nearby = weeks[max(0, i - 4) : i] + weeks[i + 1 : i + 5]
            own, usual_pattern = [], []
            for unit, cases in week.cases.items():
                others = [w.cases[unit] for w in nearby if unit in w.cases]
                if others and (week.start, unit) not in doubts:
                    own.append(math.log1p(cases))
                    usual_pattern.append(statistics.median(map(math.log1p, others)))
            varied = len(set(own)) > 1 and len(set(usual_pattern)) > 1
            if week.total >= 100 and varied and statistics.correlation(own, usual_pattern) < 0.5:
                reason = "districts look mixed up"
        if reason:
            doubts.update({(week.start, unit): reason for unit in week.cases})
    return doubts


@dataclass(frozen=True)
class LagResult:
    year: int
    lag_weeks: int
    pairs: int
    exact: int
    difference: float
    correlation: float


def compare_lags(
    weeks: list[Week], bulletins: dict[date, dict[str, int]], lags: range = range(-1, 4)
) -> list[LagResult]:
    """Compare with NDCU bulletins, keyed by the Sunday that ends each week.

    Calendars differ, so a bulletin week is matched to the history week ending
    within three days of it, moved by the lag. Difference is the sum of absolute
    differences divided by all bulletin cases.
    """
    by_end = {week.end: week for week in weeks}
    results: list[LagResult] = []
    for year in sorted({end.year for end in bulletins}):
        for lag in lags:
            pairs: list[tuple[int, int]] = []
            for end, units in bulletins.items():
                if end.year != year:
                    continue
                target = end + timedelta(weeks=lag)
                near = (by_end.get(target + timedelta(days=d)) for d in range(-3, 4))
                if week := next((w for w in near if w), None):
                    pairs += [(week.cases[u], n) for u, n in units.items() if u in week.cases]
            official = sum(n for _, n in pairs)
            if len(pairs) < 100 or not official:
                continue
            results.append(
                LagResult(
                    year=year,
                    lag_weeks=lag,
                    pairs=len(pairs),
                    exact=sum(h == n for h, n in pairs),
                    difference=sum(abs(h - n) for h, n in pairs) / official,
                    correlation=statistics.correlation(*zip(*pairs, strict=True)),
                )
            )
    return results


@dataclass(frozen=True)
class Overlap:
    """How the history compares with bulletins once both cover the same days."""

    year: int
    pairs: int
    difference: float
    level: float  # history cases divided by bulletin cases
    correlation: float
    week_to_week: float  # the bulletins' own change from one week to the next


def compare_same_days(
    weeks: list[Week],
    bulletins: dict[date, dict[str, int]],
    doubts: dict[tuple[date, str], str],
) -> list[Overlap]:
    """Share each history week evenly over its days, then add up Monday to Sunday.

    Doubtful values are left out. Difference is defined as in compare_lags.
    """
    per_day: dict[tuple[date, str], float] = {}
    for week in weeks:
        length = (week.end - week.start).days + 1
        for unit, cases in week.cases.items():
            if (week.start, unit) not in doubts:
                for d in range(length):
                    per_day[week.start + timedelta(days=d), unit] = cases / length

    pairs: dict[int, list[tuple[float, int]]] = defaultdict(list)
    changes: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for end, units in sorted(bulletins.items()):
        before = bulletins.get(end - timedelta(days=7), {})
        for unit, official in units.items():
            days = [per_day.get((end - timedelta(days=d), unit)) for d in range(7)]
            known = [cases for cases in days if cases is not None]
            if len(known) == 7:
                pairs[end.year].append((sum(known), official))
                if unit in before:
                    changes[end.year].append((before[unit], official))

    results = []
    for year, matched in sorted(pairs.items()):
        official_total = sum(n for _, n in matched)
        change_total = sum(n for _, n in changes[year])
        if len(matched) < 100 or not official_total or not change_total:
            continue
        results.append(
            Overlap(
                year=year,
                pairs=len(matched),
                difference=sum(abs(h - n) for h, n in matched) / official_total,
                level=sum(h for h, _ in matched) / official_total,
                correlation=statistics.correlation(*zip(*matched, strict=True)),
                week_to_week=sum(abs(a - b) for a, b in changes[year]) / change_total,
            )
        )
    return results

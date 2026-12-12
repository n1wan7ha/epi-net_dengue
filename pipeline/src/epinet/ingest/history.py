"""Load weekly dengue history for 2006-2026 from the denguedatahub package.

The numbers come from the Epidemiology Unit's Weekly Epidemiological Reports, not
from NDCU bulletins. The file is GPL-3, so it is downloaded from a fixed version
and never copied into this repository. Odd weeks are flagged, not corrected.
"""

from __future__ import annotations

import csv
import hashlib
import io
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
        around = [w.total for w in weeks[max(0, i - 2) : i] + weeks[i + 1 : i + 3]]
        if len(around) == 4:
            usual = statistics.median(around)
            if usual >= 100 and not usual / 3 <= week.total <= usual * 2.5:
                issues.append((week.start, f"total {week.total}, nearby weeks about {usual:.0f}"))
    return issues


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

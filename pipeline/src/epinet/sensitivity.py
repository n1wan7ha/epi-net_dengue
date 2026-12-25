"""Sensitivity checks of docs/analysis-plan.md, section 7.

1. Doubtful history values included in training targets and scores.
2. History rescaled to the bulletin level, by each district's 2025 ratio of
   bulletin cases to history cases over the same days (decision 8, point 5).
3. The original target: the forest predicts the rate itself (change 4).

The ratios use 2025 bulletin values, which are after the tuning and most of
the development weeks. That is fine for a sensitivity check, which chooses
nothing, but it is disclosed.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from epinet.build_cases import latest_weekly
from epinet.units import district_of

RATIO_YEAR = 2025


def history_scale(processed: Path) -> dict[str, float]:
    """Per district: bulletin cases divided by history cases on the same days.

    Each history week is shared evenly over its days, then added up over each
    bulletin week, as in the comparison of decision 8. Doubtful values and
    bulletin weeks the history does not fully cover are left out.
    """
    per_day: dict[tuple[date, str], float] = {}
    with (processed / "history_weekly.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["doubt"]:
                continue
            start, end = (date.fromisoformat(row[k]) for k in ("week_start", "week_end"))
            length = (end - start).days + 1
            for d in range(length):
                per_day[start + timedelta(days=d), row["unit"]] = float(row["cases"]) / length

    history: dict[str, float] = defaultdict(float)
    official: dict[str, float] = defaultdict(float)
    for end, units in latest_weekly(processed / "weekly_cases.csv").items():
        if end.year != RATIO_YEAR:
            continue
        for unit, cases in units.items():
            days = [per_day.get((end - timedelta(days=d), unit)) for d in range(7)]
            if all(value is not None for value in days):
                district = district_of(unit)
                history[district] += sum(v for v in days if v is not None)
                official[district] += cases
    return {d: official[d] / history[d] for d in history if history[d] > 0 and official[d] > 0}

"""The extra results of docs/analysis-plan.md, section 7 ("Also reported").

Outbreak weeks, two rules, both against past years at the same time of year:

- **75th percentile** (change 12): the rate is above the 75th percentile of
  that district's weeks in earlier years whose end falls within 17 days of the
  same day of the year (the same week and 2 either side: 5 weeks in most years,
  4 in a few, because a year is not a whole number of weeks), and there are at
  least 5 cases.
- **1.5 times the usual level** (the second rule): the rate is at least 1.5
  times the mean of those same weeks, with the same minimum of 5 cases.

Past years are at least 351 days old, so they were published long before any
forecast of the week, and doubtful values are already left out of the truth.
A forecast's chance of an outbreak comes from its quantiles; PR-AUC and the
Brier score then measure how well those chances pick out outbreak weeks.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np

from epinet.backtest import Forecasts
from epinet.features import POPULATION
from epinet.scoring import QUANTILES
from epinet.vintages import DISTRICTS, Data, Floats

Rule = Literal["75th percentile", "1.5 times usual"]
RULES: tuple[Rule, ...] = ("75th percentile", "1.5 times usual")
WINDOW_DAYS = 17  # catches 2 weeks either side, as weeks drift 1.25 days a year
MIN_CASES = 5
YEAR = 365.25
COVID = (np.datetime64("2020-01-01"), np.datetime64("2021-12-31"))

Mask = np.ndarray[tuple[int], np.dtype[np.bool_]]


def true_rates(data: Data) -> Floats:
    """Week x district, NaN where there is no trusted value."""
    cases = np.full((len(data.calendar), len(DISTRICTS)), np.nan)
    for (week, name), truth in data.truth.items():
        if week < len(data.calendar):
            cases[week, DISTRICTS.index(name)] = truth.cases
    per_100k: Floats = cases / POPULATION * 100_000
    return per_100k


def thresholds(data: Data, weeks: np.ndarray, rule: Rule) -> Floats:
    """The outbreak line for each target week and district, as a rate.

    It is the higher of the rule's level and 5 cases, so "above the line" means
    the week is an outbreak.
    """
    rates = true_rates(data)
    ends = np.array([data.calendar.days(w)[1] for w in range(len(data.calendar))], "datetime64[D]")
    least = MIN_CASES / POPULATION * 100_000
    lines = np.full((len(weeks), len(DISTRICTS)), np.nan)
    for i, week in enumerate(weeks):
        end = np.datetime64(data.calendar.days(int(week))[1])
        days = (end - ends).astype(float)
        offset = days % YEAR
        past = (days >= YEAR - WINDOW_DAYS) & (
            (offset <= WINDOW_DAYS) | (offset >= YEAR - WINDOW_DAYS)
        )
        if not past.any():
            continue
        values = rates[past]
        if rule == "75th percentile":
            level = np.nanpercentile(values, 75, axis=0)
        else:
            level = 1.5 * np.nanmean(values, axis=0)
        lines[i] = np.maximum(level, least)
    return lines


def outbreak(truth: Floats, line: Floats, rule: Rule) -> Floats:
    """1 for an outbreak week, 0 for a quiet one, NaN if unknown."""
    above = truth > line if rule == "75th percentile" else truth >= line
    known = np.isfinite(truth) & np.isfinite(line)
    return np.where(known, above.astype(float), np.nan)


def chance_above(quantiles: Floats, line: Floats) -> Floats:
    """Chance that the rate is above the line, from 7 quantiles.

    The distribution is taken as straight between quantiles. Beyond the outer
    ones it continues with the slope of the nearest piece until it reaches 0
    or 1, and never below a rate of 0.
    """
    levels = np.array(QUANTILES)
    chances = np.empty(len(line))
    for i, (q, x) in enumerate(zip(quantiles, line, strict=True)):
        low_slope = (q[1] - q[0]) / (levels[1] - levels[0])
        high_slope = (q[-1] - q[-2]) / (levels[-1] - levels[-2])
        points = np.concatenate(
            ([max(q[0] - low_slope * levels[0], 0.0)], q, [q[-1] + high_slope * (1 - levels[-1])])
        )
        cdf = np.concatenate(([0.0], levels, [1.0]))
        # Equal points (a flat stretch of zeros) take the highest level among them.
        below = np.searchsorted(points, x, side="right")
        if below == 0:
            chances[i] = 1.0
        elif below == len(points):
            chances[i] = 0.0
        elif points[below - 1] == x or points[below] == points[below - 1]:
            chances[i] = 1 - cdf[below - 1]
        else:
            share = (x - points[below - 1]) / (points[below] - points[below - 1])
            chances[i] = 1 - (cdf[below - 1] + share * (cdf[below] - cdf[below - 1]))
    return chances


def average_precision(chance: Floats, label: Floats) -> float:
    """Area under the precision-recall curve, as average precision.

    Tied chances are taken together, as in scikit-learn.
    """
    order = np.argsort(-chance, kind="stable")
    chance, label = chance[order], label[order]
    positives = label.sum()
    if positives == 0:
        return float("nan")
    last_of_tie = np.r_[np.diff(chance) != 0, True]
    hits = np.cumsum(label)[last_of_tie]
    seen = np.arange(1, len(label) + 1)[last_of_tie]
    recall = hits / positives
    precision = hits / seen
    return float(np.sum(np.diff(np.r_[0.0, recall]) * precision))


@dataclass(frozen=True)
class Detection:
    rule: Rule
    rows: int
    share: float  # of district-weeks that are outbreaks: PR-AUC of a guess
    pr_auc: float
    brier: float


def detection(
    forecasts: Forecasts, truth: Floats, line: Floats, rule: Rule, keep: Mask
) -> Detection:
    """Pooled over district-weeks: each is one yes-or-no question."""
    label = outbreak(truth, line, rule)
    use = keep & np.isfinite(label)
    chance = chance_above(forecasts.quantiles[use], line[use])
    return Detection(
        rule,
        int(use.sum()),
        float(label[use].mean()),
        average_precision(chance, label[use]),
        float(np.mean((chance - label[use]) ** 2)),
    )


def row_lines(data: Data, forecasts: Forecasts, rule: Rule) -> Floats:
    """The outbreak line for each forecast row."""
    weeks = np.unique(forecasts.target_week)
    lines = thresholds(data, weeks, rule)
    at = np.searchsorted(weeks, forecasts.target_week)
    row: Floats = lines[at, forecasts.district]
    return row


def in_covid(forecasts: Forecasts) -> Mask:
    keep: Mask = (forecasts.target_end >= COVID[0]) & (forecasts.target_end <= COVID[1])
    return keep


@dataclass(frozen=True)
class Month:
    """How one target month's forecasts sat against the truth."""

    month: int  # 1 = January
    rows: int
    too_low: float  # share with the median below the truth
    above_90: float  # share with the truth above the 90th percentile
    below_10: float  # share with the truth below the 10th percentile


def month_profile(forecasts: Forecasts, truth: Floats) -> list[Month]:
    """Bias by the month the target week ends in; rows without a truth are left out.

    A well-calibrated model has the median too low about half the time and each
    tail about 10% of the time in every month, not only on average.
    """
    q = forecasts.quantiles
    median, low, high = (QUANTILES.index(v) for v in (0.5, 0.1, 0.9))
    month = forecasts.target_end.astype("datetime64[M]").astype(int) % 12 + 1
    found = []
    for m in range(1, 13):
        use = (month == m) & np.isfinite(truth)
        if not use.any():
            continue
        t = truth[use]
        found.append(
            Month(
                m,
                int(use.sum()),
                float(np.mean(q[use, median] < t)),
                float(np.mean(t > q[use, high])),
                float(np.mean(t < q[use, low])),
            )
        )
    return found

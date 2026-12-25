"""Significance tests from the locked plan (docs/analysis-plan.md, section 7).

- Losses are averaged over the 25 districts for each target week first, because
  districts move together and are not separate evidence.
- Diebold-Mariano test on the weekly loss differences, with Newey-West (Bartlett)
  variance using `step - 1` lags (5 for the primary step 6: forecasts made in
  neighbouring weeks share errors for that long).
- The Harvey, Leybourne and Newbold (1997) small-sample correction, with a
  t distribution on n - 1 degrees of freedom.
- Holm correction within each group of tests, at 0.05.

Two checks support the Diebold-Mariano result (they are shown, not corrected):

- Giacomini-White conditional test (2006): can last known loss difference
  predict the next one? It asks whether the models differ in any predictable
  way, not only on average. Two-sided, chi-squared with 2 degrees of freedom.
- Circular block bootstrap of the mean difference, blocks of 13 weeks (a
  quarter, fixed before looking), 10,000 resamples, seed 20261225.
"""

from __future__ import annotations

import csv
import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Literal

import numpy as np

from epinet.backtest import Forecasts
from epinet.scoring import MEDIAN, wis
from epinet.vintages import DISTRICTS, Data, Floats

Loss = Literal["wis", "squared error"]
LEVEL = 0.05
BLOCK_WEEKS = 13
RESAMPLES = 10_000
SEED = 20261225


def read(path: Path, data: Data) -> Forecasts:
    """Read forecasts saved by `backtest.write`."""
    names = {name: i for i, name in enumerate(DISTRICTS)}
    origins = {data.calendar.issue_time(w).isoformat(): w for w in range(len(data.calendar))}
    origin, step, district, week, end, quantiles = [], [], [], [], [], []
    with path.open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            last = date.fromisoformat(row["target_week_end"])
            origin.append(origins[row["issued"]])
            step.append(int(row["step"]))
            district.append(names[row["district"]])
            week.append(data.calendar.index(last))
            end.append(last)
            quantiles.append([float(v) for k, v in row.items() if k.startswith("q")])
    return Forecasts(
        np.array(origin, dtype=np.int64),
        np.array(step, dtype=np.int64),
        np.array(district, dtype=np.int64),
        np.array(week, dtype=np.int64),
        np.array(end, dtype="datetime64[D]"),
        np.array(quantiles),
    )


def weekly_loss(forecasts: Forecasts, truth: Floats, step: int, loss: Loss) -> dict[int, float]:
    """Mean loss over districts for each target week, at one step."""
    rows = (forecasts.step == step) & np.isfinite(truth)
    if loss == "wis":
        values = wis(forecasts.quantiles[rows], truth[rows])
    else:
        values = (forecasts.quantiles[rows, MEDIAN] - truth[rows]) ** 2
    weeks = forecasts.target_week[rows]
    return {int(w): float(values[weeks == w].mean()) for w in np.unique(weeks)}


@dataclass(frozen=True)
class Result:
    label: str
    loss: Loss
    step: int
    weeks: int
    main: float  # mean weekly loss of the main model
    other: float
    statistic: float
    p: float
    gw_p: float = math.nan
    bootstrap_p: float = math.nan
    holm_p: float = math.nan

    @property
    def better(self) -> float:
        """How much lower the main model's loss is, as a share of the other's."""
        return 1 - self.main / self.other

    @property
    def passed(self) -> bool:
        return self.holm_p < LEVEL


def newey_west(d: Floats, lags: int) -> float:
    """Long-run variance of `d` with Bartlett weights."""
    centred = d - d.mean()
    n = len(d)
    total = float(centred @ centred) / n
    for k in range(1, lags + 1):
        total += 2 * (1 - k / (lags + 1)) * float(centred[k:] @ centred[:-k]) / n
    return total


def diebold_mariano(d: Floats, step: int, *, two_sided: bool = False) -> tuple[float, float]:
    """Test whether the mean of d = loss(main) - loss(other) is below zero.

    One-sided by default (the main model is better). Returns the corrected
    statistic and its p-value.
    """
    from scipy.stats import t

    n = len(d)
    variance = newey_west(d, step - 1)
    if variance <= 0:
        return math.nan, math.nan
    statistic = float(d.mean()) / math.sqrt(variance / n)
    # Small-sample correction; h is how far ahead the forecasts reach.
    h = step
    statistic *= math.sqrt((n + 1 - 2 * h + h * (h - 1) / n) / n)
    one_sided = float(t.cdf(statistic, n - 1))
    p = 2 * min(one_sided, 1 - one_sided) if two_sided else one_sided
    return statistic, p


def giacomini_white(d: Floats, step: int) -> float:
    """p-value of the conditional test with instruments (1, d known `step` weeks before)."""
    from scipy.stats import chi2

    instruments = np.column_stack([np.ones(len(d) - step), d[:-step]])
    z = instruments * d[step:, None]  # one row per week
    n = len(z)
    mean = z.mean(axis=0)
    centred = z - mean
    omega = centred.T @ centred / n
    for k in range(1, step):  # Newey-West, step - 1 lags
        gamma = centred[k:].T @ centred[:-k] / n
        omega += (1 - k / step) * (gamma + gamma.T)
    try:
        statistic = n * float(mean @ np.linalg.solve(omega, mean))
    except np.linalg.LinAlgError:
        return math.nan
    return float(chi2.sf(statistic, instruments.shape[1]))


def block_bootstrap(d: Floats, *, two_sided: bool = False) -> float:
    """p-value that the mean of d is below zero, from a circular block bootstrap."""
    rng = np.random.default_rng(SEED)
    n = len(d)
    blocks = math.ceil(n / BLOCK_WEEKS)
    starts = rng.integers(0, n, size=(RESAMPLES, blocks))
    index = (starts[:, :, None] + np.arange(BLOCK_WEEKS)).reshape(RESAMPLES, -1)[:, :n] % n
    # Centre on the observed mean, so the resamples show what chance alone would give.
    centred = d[index].mean(axis=1) - d.mean()
    one_sided = float((centred <= d.mean()).mean())
    return 2 * min(one_sided, 1 - one_sided) if two_sided else one_sided


def compare(
    label: str,
    main: Forecasts,
    other: Forecasts,
    truth_main: Floats,
    truth_other: Floats,
    step: int,
    loss: Loss,
    *,
    two_sided: bool = False,
) -> Result:
    """One test on the target weeks both models forecast."""
    a = weekly_loss(main, truth_main, step, loss)
    b = weekly_loss(other, truth_other, step, loss)
    weeks = sorted(set(a) & set(b))
    la = np.array([a[w] for w in weeks])
    lb = np.array([b[w] for w in weeks])
    d = la - lb
    statistic, p = diebold_mariano(d, step, two_sided=two_sided)
    return Result(
        label,
        loss,
        step,
        len(weeks),
        float(la.mean()),
        float(lb.mean()),
        statistic,
        p,
        giacomini_white(d, step),
        block_bootstrap(d, two_sided=two_sided),
    )


def holm(results: Sequence[Result]) -> list[Result]:
    """Holm's step-down correction. Adjusted p-values never decrease with rank."""
    order = sorted(range(len(results)), key=lambda i: results[i].p)
    adjusted = [math.nan] * len(results)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(results) - rank) * results[i].p))
        adjusted[i] = running
    return [replace(r, holm_p=holm_p) for r, holm_p in zip(results, adjusted, strict=True)]

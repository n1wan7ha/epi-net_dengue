"""SARIMA, negative binomial regression and LightGBM quantiles.

Rules are in docs/analysis-plan.md, section 5. Settings the plan leaves open are
fixed here, before any of these models was scored:

- SARIMA (1,0,1)(1,1,0)52 is fitted to log(1 + rate) over the newest 8 years.
- Negative binomial regression uses the same 51 inputs and the time of year. Its
  dispersion comes from a Poisson fit first (Cameron and Trivedi's method).
- LightGBM uses 300 trees and the forest's growth target.
"""

from __future__ import annotations

import warnings
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    import lightgbm as lgb

from epinet import baselines, features
from epinet.features import POPULATION, Rows, Snapshot, rate
from epinet.scoring import QUANTILES
from epinet.vintages import DISTRICTS, Data, Floats

REFIT = timedelta(weeks=4)
TREES = 300
SARIMA_YEARS = 8
FIRST_ORIGIN = max(features.CASE_LAGS) + 2


@dataclass
class TrainingRows:
    """Training rows for past issue times. Snapshots are kept between calls.

    A snapshot for an earlier issue time depends only on what was known then,
    so it is the same whichever later `past` it was built from.
    """

    snapshots: dict[int, Snapshot] = field(default_factory=dict)
    with_indices: bool = False

    def rows(self, past: Data, when: datetime, step: int) -> Rows:
        origin = FIRST_ORIGIN
        while past.calendar.issue_time(origin) <= when:
            if origin not in self.snapshots:
                issued = past.calendar.issue_time(origin)
                self.snapshots[origin] = features.snapshot(past.known_at(issued))
            origin += 1
        built = [self.snapshots[o] for o in range(FIRST_ORIGIN, origin)]
        rows = features.rows_for_step(past, built, step, with_indices=self.with_indices)
        return rows.trainable(when)


def _current(past: Data, when: datetime, step: int, *, with_indices: bool = False) -> Rows:
    built = [features.snapshot(past.known_at(when))]
    return features.rows_for_step(past, built, step, with_indices=with_indices)


def _due(last: datetime | None, when: datetime, every: timedelta = REFIT) -> bool:
    return last is None or when - last >= every


class Sarima:
    name = "sarima"

    def __init__(self) -> None:
        self.params: dict[int, Floats | None] = {}
        self.fitted_year: int | None = None
        self.failures = 0

    def forecast(self, past: Data, when: datetime, steps: Sequence[int]) -> Floats:
        from scipy.stats import norm
        from statsmodels.tsa.statespace.sarimax import SARIMAX

        known = past.known_at(when)
        series = np.log1p(rate(known.cases))[-52 * SARIMA_YEARS :]
        if self.fitted_year != when.year:  # settings once a year
            self.params = {d: self._fit(series[:, d]) for d in range(len(DISTRICTS))}
            self.fitted_year = when.year
        fallback = baselines.SeasonalNaive().forecast(past, when, steps)
        z = norm.ppf(QUANTILES)
        result = fallback.copy()
        for d, params in self.params.items():
            if params is None:
                continue
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                model = SARIMAX(series[:, d], order=(1, 0, 1), seasonal_order=(1, 1, 0, 52))
                ahead = model.filter(params).get_forecast(max(steps))
            mean, spread = ahead.predicted_mean, ahead.se_mean
            for s, step in enumerate(steps):
                logs = mean[step - 1] + z * spread[step - 1]
                result[s, d] = np.maximum(np.expm1(logs), 0)
        return result

    def _fit(self, series: Floats) -> Floats | None:
        from statsmodels.tsa.statespace.sarimax import SARIMAX

        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                model = SARIMAX(series, order=(1, 0, 1), seasonal_order=(1, 1, 0, 52))
                fitted = model.fit(disp=False)
            params: Floats = np.asarray(fitted.params)
            if fitted.mle_retvals.get("converged") and np.isfinite(params).all():
                return params
        except (ValueError, np.linalg.LinAlgError):
            pass
        self.failures += 1
        return None


class NegativeBinomial:
    name = "negative-binomial"

    def __init__(self) -> None:
        self.training = TrainingRows()
        self.fits: dict[int, tuple[Floats, Floats, Floats, float]] = {}
        self.fitted: datetime | None = None

    def forecast(self, past: Data, when: datetime, steps: Sequence[int]) -> Floats:
        from scipy.stats import nbinom

        if _due(self.fitted, when):
            self.fits = {step: _fit_nb(self.training.rows(past, when, step)) for step in steps}
            self.fitted = when
        result = []
        for step in steps:
            centre, scale, beta, alpha = self.fits[step]
            current = _current(past, when, step)
            counts = _nb_mean(current.inputs, centre, scale, beta)
            n, p = 1 / alpha, 1 / (1 + alpha * counts)
            cases = nbinom.ppf(np.array(QUANTILES)[None, :], n, p[:, None])
            result.append(rate(cases.T).T)
        return np.array(result)


def _design(inputs: Floats, centre: Floats, scale: Floats) -> Floats:
    filled = np.where(np.isfinite(inputs), inputs, centre)
    design: Floats = np.column_stack([np.ones(len(inputs)), (filled - centre) / scale])
    return design


def _offset(rows: int) -> Floats:
    """log(population / 100,000), so that the model predicts counts."""
    per_district = np.log(POPULATION / 100_000)
    offset: Floats = np.tile(per_district, rows // len(DISTRICTS))
    return offset


def _nb_mean(inputs: Floats, centre: Floats, scale: Floats, beta: Floats) -> Floats:
    linear = _design(inputs, centre, scale) @ beta + _offset(len(inputs))
    mean: Floats = np.exp(np.minimum(linear, 20))
    return mean


def _fit_nb(rows: Rows) -> tuple[Floats, Floats, Floats, float]:
    import statsmodels.api as sm

    keep = np.isfinite(rows.inputs).all(axis=1)
    inputs = rows.inputs[keep]
    counts = np.round(rows.true_rate[keep] * POPULATION[rows.district[keep]] / 100_000)
    offset = np.log(POPULATION[rows.district[keep]] / 100_000)
    centre = inputs.mean(axis=0)
    scale = np.where(inputs.std(axis=0) > 0, inputs.std(axis=0), 1.0)
    design = np.column_stack([np.ones(len(inputs)), (inputs - centre) / scale])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        poisson = sm.GLM(counts, design, family=sm.families.Poisson(), offset=offset).fit()
        mean = poisson.fittedvalues
        alpha = max(float(np.mean(((counts - mean) ** 2 - mean) / mean**2)), 1e-3)
        family = sm.families.NegativeBinomial(alpha=alpha)
        fitted = sm.GLM(counts, design, family=family, offset=offset).fit()
    return centre, scale, np.asarray(fitted.params), alpha


class LightGbm:
    """One model per step and quantile, on the growth target."""

    def __init__(self, leaves: int = 15, learning_rate: float = 0.05) -> None:
        self.leaves = leaves
        self.learning_rate = learning_rate
        self.name = f"lightgbm-{leaves}-{learning_rate}"
        self.training = TrainingRows()
        self.fits: dict[tuple[int, float], lgb.Booster] = {}
        self.fitted: datetime | None = None

    def forecast(self, past: Data, when: datetime, steps: Sequence[int]) -> Floats:
        import lightgbm as lgb

        if _due(self.fitted, when):
            self.fits = {}
            for step in steps:
                rows = self.training.rows(past, when, step)
                train = lgb.Dataset(rows.inputs, rows.target, free_raw_data=False)
                for q in QUANTILES:
                    settings = {
                        "objective": "quantile",
                        "alpha": q,
                        "num_leaves": self.leaves,
                        "learning_rate": self.learning_rate,
                        "verbose": -1,
                        "seed": 0,
                        "num_threads": 4,
                    }
                    self.fits[step, q] = lgb.train(settings, train, num_boost_round=TREES)
            self.fitted = when
        result = []
        for step in steps:
            current = _current(past, when, step)
            growth = np.column_stack(
                [self.fits[step, q].predict(current.inputs) for q in QUANTILES]
            )
            logs = np.sort(current.base[:, None] + growth, axis=1)
            result.append(np.maximum(np.expm1(logs), 0))
        return np.array(result)


def lightgbm_settings() -> list[tuple[int, float]]:
    """The grid in the analysis plan."""
    return [(leaves, rate_) for leaves in (15, 31) for rate_ in (0.05, 0.1)]


__all__ = ["LightGbm", "NegativeBinomial", "Sarima", "TrainingRows", "lightgbm_settings"]

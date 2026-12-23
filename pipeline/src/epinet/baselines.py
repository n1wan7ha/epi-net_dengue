"""The two simplest baselines: persistence and 52-week seasonal-naive.

Their ranges come from the spread of their own past errors on the log scale,
using the newest 156 visible weeks of each district (docs/analysis-plan.md).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

import numpy as np

from epinet.features import rate
from epinet.scoring import QUANTILES
from epinet.vintages import Data, Floats

ERROR_WEEKS = 156
SEASON = 52


def _spread(log_rates: Floats, distance: int) -> Floats:
    """Quantiles of log(1 + rate) changes over `distance` weeks, per district."""
    recent = log_rates[-(ERROR_WEEKS + distance) :]
    changes = recent[distance:] - recent[:-distance]
    spread: Floats = np.nanquantile(changes, QUANTILES, axis=0).T
    return spread


def _forecast(point: Floats, spread: Floats) -> Floats:
    quantiles: Floats = np.maximum(np.expm1(np.log1p(point)[:, None] + spread), 0)
    return quantiles


class Persistence:
    name = "persistence"

    def forecast(self, past: Data, when: datetime, steps: Sequence[int]) -> Floats:
        """Steps x districts x quantiles, in cases per 100,000."""
        log_rates = np.log1p(rate(past.known_at(when).cases))
        newest = np.expm1(log_rates[-1])
        return np.array([_forecast(newest, _spread(log_rates, step)) for step in steps])


class SeasonalNaive:
    name = "seasonal-naive"

    def forecast(self, past: Data, when: datetime, steps: Sequence[int]) -> Floats:
        log_rates = np.log1p(rate(past.known_at(when).cases))
        spread = _spread(log_rates, SEASON)
        newest = len(log_rates) - 1
        return np.array(
            [_forecast(np.expm1(log_rates[newest + step - SEASON]), spread) for step in steps]
        )

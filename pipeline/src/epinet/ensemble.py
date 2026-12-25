"""The ensemble of change 15 in docs/analysis-plan.md (secondary only).

For each quantile, the median of three forecasts: the main model (the forest
with calibration), the better foundation model on development weeks (raw
Chronos-2: WIS 1.14 against 1.20 for TimesFM 2.5 at step 6) and seasonal-naive.
The median of three ordered sets of quantiles is itself ordered.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

import numpy as np

from epinet.backtest import Forecaster, Forecasts
from epinet.vintages import Data, Floats

MEMBERS = ("forest-5-third", "chronos-2", "seasonal-naive")


def median_of(quantiles: Sequence[Floats]) -> Floats:
    """Element-wise median of the members' quantiles."""
    combined: Floats = np.median(np.stack(quantiles), axis=0)
    return combined


class Ensemble:
    """Runs its members each week, for live forecasts."""

    name = "ensemble"

    def __init__(self, members: Sequence[Forecaster]) -> None:
        self.members = members
        self.warmup_weeks = max(getattr(m, "warmup_weeks", 0) for m in members)

    def forecast(self, past: Data, when: datetime, steps: Sequence[int]) -> Floats:
        return median_of([m.forecast(past, when, steps) for m in self.members])


def combine(members: Sequence[Forecasts]) -> Forecasts:
    """The ensemble from saved backtests, on the rows every member has."""
    keys = [
        {
            (int(o), int(s), int(d)): i
            for i, (o, s, d) in enumerate(zip(f.target_week, f.step, f.district, strict=True))
        }
        for f in members
    ]
    shared = sorted(set.intersection(*(set(k) for k in keys)))
    first = members[0]
    rows = np.array([keys[0][key] for key in shared], dtype=np.int64)
    combined = median_of(
        [f.quantiles[[k[key] for key in shared]] for f, k in zip(members, keys, strict=True)]
    )
    return Forecasts(
        first.origin[rows],
        first.step[rows],
        first.district[rows],
        first.target_week[rows],
        first.target_end[rows],
        combined,
    )

"""Forecast scores: weighted interval score, coverage, MAE, RMSE and MASE.

Definitions follow docs/analysis-plan.md and Bracher et al. (2021).
"""

from __future__ import annotations

import numpy as np

from epinet.vintages import Floats

QUANTILES = (0.025, 0.1, 0.25, 0.5, 0.75, 0.9, 0.975)
MEDIAN = QUANTILES.index(0.5)
# Central ranges as (lower, upper) positions in QUANTILES, with alpha = 1 - level.
RANGES = {0.95: (0, 6), 0.8: (1, 5), 0.5: (2, 4)}


def interval_score(lower: Floats, upper: Floats, truth: Floats, alpha: float) -> Floats:
    below = np.maximum(lower - truth, 0)
    above = np.maximum(truth - upper, 0)
    score: Floats = (upper - lower) + 2 / alpha * (below + above)
    return score


def wis(quantiles: Floats, truth: Floats) -> Floats:
    """Weighted interval score for each row. Quantiles are rows x QUANTILES."""
    total = 0.5 * np.abs(truth - quantiles[:, MEDIAN])
    for level, (low, high) in RANGES.items():
        alpha = 1 - level
        total = total + alpha / 2 * interval_score(
            quantiles[:, low], quantiles[:, high], truth, alpha
        )
    score: Floats = total / (len(RANGES) + 0.5)
    return score


def covered(quantiles: Floats, truth: Floats, level: float) -> Floats:
    low, high = RANGES[level]
    inside: Floats = ((quantiles[:, low] <= truth) & (truth <= quantiles[:, high])).astype(float)
    return inside


def check_quantiles(quantiles: Floats) -> None:
    """Quantiles must not cross and rates cannot be negative."""
    if (np.diff(quantiles, axis=-1) < -1e-9).any():
        raise ValueError("Quantiles cross")
    if (quantiles < 0).any():
        raise ValueError("Negative forecast")

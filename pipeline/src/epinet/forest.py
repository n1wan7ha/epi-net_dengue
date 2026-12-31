"""The main model: a quantile regression forest with split-conformal calibration.

Rules are in docs/analysis-plan.md, section 5:

- One forest per step, 500 trees, predicting growth on the log scale (the
  change of log(1 + rate) from the mean of the newest 4 visible weeks).
- Refitted every 4 weeks on outcomes published by the issue time.
- Each range is widened (or narrowed) using the newest 26 finished forecasts of
  the same district and step. "Finished" means the true value was published by
  the issue time. Scores are on the log scale, as in conformalized quantile
  regression (Romano, Patterson and Candes, 2019).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Literal

import numpy as np

from epinet import features
from epinet.features import rate
from epinet.models import TrainingRows, _current, _due
from epinet.scoring import QUANTILES, RANGES
from epinet.vintages import DISTRICTS, Data, Floats

if TYPE_CHECKING:
    from quantile_forest import RandomForestQuantileRegressor

TREES = 500
CALIBRATION_WEEKS = 26
LEAF_SIZES = (5, 10, 20, 40)
FEATURE_SHARES = {"third": 1 / 3, "half": 1 / 2}
Calibration = Literal["district", "pooled", "none"]


@dataclass
class Past:
    """Forecasts this model has made, kept to calibrate later ones."""

    target_week: list[int] = field(default_factory=list)
    log_quantiles: list[Floats] = field(default_factory=list)  # districts x quantiles

    def finished(self, data: Data, newest: int) -> tuple[Floats, Floats]:
        """The newest finished forecasts: (weeks x districts x quantiles, weeks x districts).

        A forecast is finished when its true value is in `data`, which holds only
        what was published by the issue time. Missing truths are NaN.
        """
        keep = range(max(0, len(self.target_week) - newest), len(self.target_week))
        weeks = [self.target_week[i] for i in keep]
        cases = [
            [t.cases if (t := data.truth.get((w, name))) else np.nan for name in DISTRICTS]
            for w in weeks
        ]
        truth = np.log1p(rate(np.array(cases, dtype=float).reshape(len(weeks), len(DISTRICTS))))
        quantiles = np.array([self.log_quantiles[i] for i in keep]).reshape(
            len(weeks), len(DISTRICTS), len(QUANTILES)
        )
        # No forecast was possible when a recent week was missing (history experiment).
        truth[~np.isfinite(quantiles).all(axis=2)] = np.nan
        return quantiles, truth


def correction(quantiles: Floats, truth: Floats, level: float) -> Floats:
    """How far to move one range outwards, per district (CQR).

    `quantiles` is cases x 2 (lower, upper) and `truth` is cases, on the log
    scale. A negative value narrows a range that was too wide.
    """
    finished = np.isfinite(truth)
    scores = np.maximum(
        quantiles[finished, 0] - truth[finished], truth[finished] - quantiles[finished, 1]
    )
    n = len(scores)
    if n == 0:
        return np.zeros(())
    rank = min(math.ceil((n + 1) * level), n)
    moved: Floats = np.sort(scores)[rank - 1]
    return moved


def calibrate(raw: Floats, past: Floats, truth: Floats, how: Calibration) -> Floats:
    """Move each range of `raw` (districts x quantiles, log scale).

    `past` is weeks x districts x quantiles and `truth` weeks x districts, the
    newest finished forecasts, newest last.
    """
    if how == "none":
        return raw
    result = raw.copy()
    for level, (low, high) in RANGES.items():
        if how == "pooled":
            pooled = past[-CALIBRATION_WEEKS:][..., [low, high]].reshape(-1, 2)
            moved = np.full(
                len(DISTRICTS), correction(pooled, truth[-CALIBRATION_WEEKS:].ravel(), level)
            )
        else:
            moved = np.array(
                [
                    correction(
                        _newest(past[:, d, [low, high]], truth[:, d]),
                        _newest_truth(truth[:, d]),
                        level,
                    )
                    for d in range(len(DISTRICTS))
                ]
            )
        result[:, low] -= moved
        result[:, high] += moved
    sorted_: Floats = np.sort(result, axis=1)
    return sorted_


def _newest(quantiles: Floats, truth: Floats) -> Floats:
    finished: Floats = quantiles[np.isfinite(truth)][-CALIBRATION_WEEKS:]
    return finished


def _newest_truth(truth: Floats) -> Floats:
    finished: Floats = truth[np.isfinite(truth)][-CALIBRATION_WEEKS:]
    return finished


class Forest:
    # Start this many weeks before a period, so calibration is ready at its first week.
    warmup_weeks = CALIBRATION_WEEKS + 14

    def __init__(
        self,
        min_leaf: int = 10,
        share: str = "third",
        calibration: Calibration = "district",
        without: str | None = None,
        target: Literal["growth", "rate"] = "growth",
        indices: bool = False,
    ) -> None:
        """`without` is "climate" or "neighbours", for the ablations.

        `target="rate"` is the original target of the plan (change 4), a
        sensitivity check: the forest predicts the rate itself.
        `indices` adds the 3 ocean index inputs (change 14).
        """
        self.min_leaf = min_leaf
        self.share = share
        self.calibration = calibration
        self.columns = _kept_columns(without)
        self.indices = indices
        if indices:
            self.columns += [len(features.NAMES) + i for i in range(len(features.INDEX_NAMES))]
        suffix = "" if calibration == "district" else f"-{calibration}"
        suffix += f"-no-{without}" if without else ""
        suffix += "-rate" if target == "rate" else ""
        suffix += "-indices" if indices else ""
        self.target = target
        self.name = f"forest-{min_leaf}-{share}{suffix}"
        self.training = TrainingRows(with_indices=indices)
        self.fits: dict[int, tuple[RandomForestQuantileRegressor, Floats]] = {}
        self.fitted: datetime | None = None
        self.past: dict[int, Past] = {}

    def forecast(self, past: Data, when: datetime, steps: Sequence[int]) -> Floats:
        if _due(self.fitted, when):
            self.fits = {step: self._fit(past, when, step) for step in steps}
            self.fitted = when
        result = []
        for step in steps:
            forest, fill = self.fits[step]
            current = _current(past, when, step, with_indices=self.indices)
            chosen = current.inputs[:, self.columns]
            inputs = np.where(np.isfinite(chosen), chosen, fill)
            predicted = np.asarray(forest.predict(inputs, quantiles=list(QUANTILES)))
            if self.target == "rate":
                raw = np.sort(np.log1p(np.maximum(predicted, 0)), axis=1)
            else:
                raw = np.sort(current.base[:, None] + predicted, axis=1)
            mine = self.past.setdefault(step, Past())
            # Keep enough for 26 finished values even when some are missing.
            old, truth = mine.finished(past, 2 * CALIBRATION_WEEKS + step + 4)
            logs = calibrate(raw, old, truth, self.calibration)
            mine.target_week.append(int(current.target_week[0]))
            mine.log_quantiles.append(raw)
            result.append(np.maximum(np.expm1(logs), 0))
        return np.array(result)

    def _fit(
        self, past: Data, when: datetime, step: int
    ) -> tuple[RandomForestQuantileRegressor, Floats]:
        from quantile_forest import RandomForestQuantileRegressor

        rows = self.training.rows(past, when, step)
        chosen = rows.inputs[:, self.columns]
        fill: Floats = np.nanmedian(chosen, axis=0)
        fill = np.where(np.isfinite(fill), fill, 0.0)
        inputs = np.where(np.isfinite(chosen), chosen, fill)
        forest = RandomForestQuantileRegressor(
            n_estimators=TREES,
            min_samples_leaf=self.min_leaf,
            max_features=FEATURE_SHARES[self.share],
            random_state=0,
            n_jobs=-1,
        )
        forest.fit(inputs, rows.true_rate if self.target == "rate" else rows.target)
        return forest, fill


def _kept_columns(without: str | None) -> list[int]:
    """Input columns to use. Rows hold the inputs in the order of `features.NAMES`."""
    dropped = {
        None: (),
        "climate": features.CLIMATE_NAMES,
        "neighbours": features.NEIGHBOUR_NAMES,
    }[without]
    return [i for i, name in enumerate(features.NAMES) if name not in dropped]


def settings() -> list[tuple[int, str]]:
    """The grid in the analysis plan, chosen on the tuning period at step 6."""
    return [(leaf, share) for leaf in LEAF_SIZES for share in FEATURE_SHARES]

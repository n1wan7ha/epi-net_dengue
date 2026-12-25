"""Pretrained forecasters, used zero-shot: Chronos-2 and TimesFM 2.5.

Rules from docs/analysis-plan.md, section 5, plus choices fixed here before
any of them was scored:

- Each model sees the same visible data as the others: each district's weekly
  rate (cases per 100,000) up to the newest published week, as `known_at` gives
  it. Gaps inside the series are filled by straight lines; the models get no
  climate or neighbour inputs.
- At most the newest 1,024 weeks (TimesFM 2.5's longest context; Chronos-2 is
  given the same).
- Quantiles below zero are set to zero, and crossing quantiles are sorted.
- TimesFM 2.5 gives 10% to 90%. Its 10% stands in for 2.5% and its 90% for 97.5%,
  as the plan says; calibration can then widen them. 25% and 75% lie exactly
  between two of its outputs, so the average of those two is used.
- Each is reported raw and with the same split-conformal calibration as the forest.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

import numpy as np

from epinet.features import rate
from epinet.forest import CALIBRATION_WEEKS, Calibration, Past, calibrate
from epinet.scoring import QUANTILES
from epinet.vintages import Data, Floats

CONTEXT_WEEKS = 1024
CHRONOS = "amazon/chronos-2"
TIMESFM = "google/timesfm-2.5-200m-pytorch"
# TimesFM 2.5 quantile output: the mean, then 10%, 20%, ... 90%.
TIMESFM_COLUMNS = {0.025: 1, 0.1: 1, 0.25: None, 0.5: 5, 0.75: None, 0.9: 9, 0.975: 9}


def context(past: Data, when: datetime) -> Floats:
    """Weeks x districts of rates, gaps filled by straight lines, newest last."""
    rates = rate(past.known_at(when).cases)[-CONTEXT_WEEKS:]
    filled = rates.copy()
    weeks = np.arange(len(rates))
    for d in range(rates.shape[1]):
        ok = np.isfinite(rates[:, d])
        if ok.any() and not ok.all():
            filled[:, d] = np.interp(weeks, weeks[ok], rates[ok, d])
    return filled


def _tidy(quantiles: Floats) -> Floats:
    """No negative rates and no crossing quantiles."""
    tidy: Floats = np.sort(np.maximum(quantiles, 0), axis=-1)
    return tidy


class Foundation:
    """Shared part: calibration of the raw output, the same as for the forest."""

    warmup_weeks = CALIBRATION_WEEKS + 14
    base_name = ""

    def __init__(self, calibration: Calibration = "none") -> None:
        self.calibration = calibration
        suffix = {"none": "", "district": "-calibrated", "pooled": "-pooled"}[calibration]
        self.name = self.base_name + suffix
        self.past: dict[int, Past] = {}
        self.model: Any = None

    def raw(self, series: Floats, steps: int) -> Floats:
        """Districts x steps x quantiles, in rates."""
        raise NotImplementedError

    def forecast(self, past: Data, when: datetime, steps: Sequence[int]) -> Floats:
        series = context(past, when)
        newest = past.known_at(when).newest_week
        raw = _tidy(self.raw(series, max(steps)))
        result = []
        for step in steps:
            logs = np.log1p(raw[:, step - 1])
            mine = self.past.setdefault(step, Past())
            old, truth = mine.finished(past, 2 * CALIBRATION_WEEKS + step + 4)
            moved = calibrate(logs, old, truth, self.calibration)
            mine.target_week.append(newest + step)
            mine.log_quantiles.append(logs)
            result.append(np.maximum(np.expm1(moved), 0))
        return np.array(result)


class Chronos2(Foundation):
    base_name = "chronos-2"

    def raw(self, series: Floats, steps: int) -> Floats:
        import torch
        from chronos import Chronos2Pipeline

        if self.model is None:
            device = "cuda" if torch.cuda.is_available() else "cpu"
            self.model = Chronos2Pipeline.from_pretrained(CHRONOS, device_map=device)
        inputs = [torch.tensor(series[:, d], dtype=torch.float32) for d in range(series.shape[1])]
        quantiles, _ = self.model.predict_quantiles(
            inputs, prediction_length=steps, quantile_levels=list(QUANTILES)
        )
        # One tensor per district, shaped (1, steps, quantiles).
        return np.stack([q[0].cpu().numpy() for q in quantiles]).astype(float)


class TimesFm25(Foundation):
    base_name = "timesfm-2.5"

    def raw(self, series: Floats, steps: int) -> Floats:
        import timesfm
        import torch

        if self.model is None:
            torch.set_float32_matmul_precision("high")
            self.model = timesfm.TimesFM_2p5_200M_torch.from_pretrained(TIMESFM)
            self.model.compile(
                timesfm.ForecastConfig(
                    max_context=CONTEXT_WEEKS,
                    max_horizon=128,
                    normalize_inputs=True,
                    use_continuous_quantile_head=True,
                    force_flip_invariance=True,
                    infer_is_positive=True,
                    fix_quantile_crossing=True,
                    per_core_batch_size=32,
                )
            )
        inputs = [series[:, d] for d in range(series.shape[1])]
        point, quantiles = self.model.forecast(horizon=steps, inputs=inputs)
        quantiles = np.asarray(quantiles, dtype=float)  # districts x steps x 10
        columns = []
        for q, column in TIMESFM_COLUMNS.items():
            if column is not None:
                columns.append(quantiles[:, :, column])
            else:  # 25% and 75% lie between two outputs: halfway on the quantile scale
                low, high = int(q * 10), int(q * 10) + 1
                columns.append((quantiles[:, :, low] + quantiles[:, :, high]) / 2)
        del point
        return np.stack(columns, axis=-1)

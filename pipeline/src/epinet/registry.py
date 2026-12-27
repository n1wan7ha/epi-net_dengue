"""Scores for the demo's model registry (the Champion/Challenger screen, FR7).

The report's gate compares models on a rolling 52-week window. The newest 52 weeks are the
sealed 2026 hold-out, so the window here is the last 52 weeks of the development period, and
scoring a sealed week raises an error. The plan makes no choices on development results:
these scores show how the gate works and do not change the live model.

All models are scored on the same district-weeks, at h = 1 to 5 with two weeks missing
(steps 3 to 7), from the saved backtests.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np

from epinet import backtest, significance
from epinet.backtest import Forecasts
from epinet.scoring import wis
from epinet.vintages import Data

SCHEMA = 1
WEEKS = 52
STEPS = (3, 4, 5, 6, 7)  # h = 1 to 5 when the two newest weeks are missing
CHAMPION = "forest-5-third"
MODELS: dict[str, tuple[str, str]] = {
    "forest-5-third": ("Quantile forest, calibrated", "The main model of the locked plan"),
    "forest-5-third-none": ("Quantile forest, not calibrated", "The same forest, raw ranges"),
    "ensemble": ("Ensemble", "Median of the forest, Chronos-2 and seasonal naive"),
    "lightgbm-15-0.05": ("LightGBM", "Boosted trees, one model per quantile"),
    "chronos-2": ("Chronos-2, zero-shot", "Pretrained foundation model, not trained on dengue"),
    "chronos-2-ft": ("Chronos-2, fine-tuned", "The same model after training on our history"),
    "sarima": ("SARIMA", "Classical time-series model, one per district"),
    "seasonal-naive": ("Seasonal naive", "The same week last year"),
}


def window(data: Data) -> list[int]:
    """The last 52 target weeks that end inside the development period."""
    first, last = backtest.PERIODS["development"]
    weeks = [w for w in range(len(data.calendar)) if first <= data.calendar.days(w)[1] <= last]
    return weeks[-WEEKS:]


def build(data: Data, saved: Mapping[str, Forecasts]) -> dict[str, Any]:
    """Score every model on the district-weeks all of them forecast."""
    weeks = window(data)
    keys: list[set[tuple[int, int, int]]] = []
    kept: dict[str, Forecasts] = {}
    for name, forecasts in saved.items():
        kept[name] = forecasts.subset(
            np.isin(forecasts.target_week, weeks) & np.isin(forecasts.step, STEPS)
        )
        f = kept[name]
        keys.append(
            set(zip(f.step.tolist(), f.district.tolist(), f.target_week.tolist(), strict=True))
        )
    if any(k != keys[0] for k in keys) or not keys[0]:
        raise ValueError("The saved backtests do not cover the same weeks")

    versions = []
    for name, f in kept.items():
        truth = backtest.truth_rate(data, f)  # refuses any sealed week
        known = np.isfinite(truth)
        score = wis(f.quantiles[known], truth[known])
        week = f.target_week[known]
        scored = np.unique(week)  # a week with only doubtful values is left out
        by_step = backtest.summarise(f, truth)
        title, about = MODELS[name]
        versions.append(
            {
                "id": name,
                "name": title,
                "about": about,
                "wis": round(float(np.mean([s.wis for s in by_step])), 4),
                "wis_by_h": [round(s.wis, 4) for s in by_step],
                "coverage_80": round(float(np.mean([s.coverage[0.8] for s in by_step])), 4),
                "mae": round(float(np.mean([s.mae for s in by_step])), 4),
                "wis_by_week": [round(float(score[week == w].mean()), 4) for w in scored],
            }
        )
    return {
        "schema": SCHEMA,
        "champion": CHAMPION,
        "period": "development",
        "first_week_end": data.calendar.days(weeks[0])[1].isoformat(),
        "last_week_end": data.calendar.days(weeks[-1])[1].isoformat(),
        "versions": versions,
    }


def read(folder: Path, data: Data) -> dict[str, Forecasts]:
    """The saved development backtests of every model on the list."""
    return {
        name: significance.read(folder / f"{name}-two_missing-development.csv", data)
        for name in MODELS
    }

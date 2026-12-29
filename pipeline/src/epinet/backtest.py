"""Rolling-origin backtest shared by every model.

At each issue time a model gets `Data.as_of(time)`, so it cannot see anything
published later. Weeks from 2026 are the sealed hold-out: their outcomes are
not joined to forecasts unless the hold-out is opened on purpose.
"""

from __future__ import annotations

import csv
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Protocol

import numpy as np

from epinet.features import rate
from epinet.scoring import QUANTILES, RANGES, check_quantiles, covered, wis
from epinet.vintages import DISTRICTS, FIRST_BULLETIN_WEEK, Data, Delay, Floats

STEPS = tuple(range(1, 8))
PRIMARY_STEP = 6
PERIODS = {
    "tuning": (date(2014, 1, 1), date(2019, 12, 31)),
    "development": (date(2020, 1, 1), date(2025, 12, 31)),
    # The last 52 development weeks again, to practise the final test (final_test.py).
    "rehearsal": (date(2025, 1, 1), date(2025, 12, 31)),
    "holdout": (FIRST_BULLETIN_WEEK, date(2026, 12, 27)),
}


class SealedHoldout(RuntimeError):
    """The 2026 outcomes may be used only once, after everything is frozen."""


class Forecaster(Protocol):
    name: str

    def forecast(self, past: Data, when: datetime, steps: Sequence[int]) -> Floats:
        """Steps x districts x QUANTILES, in cases per 100,000."""
        ...


@dataclass(frozen=True)
class Forecasts:
    """One row per origin, step and district."""

    origin: np.ndarray[tuple[int], np.dtype[np.int64]]
    step: np.ndarray[tuple[int], np.dtype[np.int64]]
    district: np.ndarray[tuple[int], np.dtype[np.int64]]
    target_week: np.ndarray[tuple[int], np.dtype[np.int64]]
    target_end: np.ndarray[tuple[int], np.dtype[np.datetime64]]
    quantiles: Floats

    def subset(self, keep: np.ndarray[tuple[int], np.dtype[np.bool_]]) -> Forecasts:
        return Forecasts(
            self.origin[keep],
            self.step[keep],
            self.district[keep],
            self.target_week[keep],
            self.target_end[keep],
            self.quantiles[keep],
        )


def run(
    model: Forecaster,
    data: Data,
    origins: Sequence[int],
    steps: Sequence[int] = STEPS,
    progress: Callable[[int, int], None] | None = None,
) -> Forecasts:
    """Forecast from each origin. `progress(done, total)` is called after each one."""
    rows: list[tuple[int, int, int, int, date]] = []
    quantiles = []
    for number, origin in enumerate(origins, 1):
        when = data.calendar.issue_time(origin)
        past = data.as_of(when)
        newest = past.known_at(when).newest_week
        predicted = model.forecast(past, when, steps)
        check_quantiles(predicted)
        for s, step in enumerate(steps):
            target = newest + step
            end = data.calendar.days(target)[1]
            for d in range(len(DISTRICTS)):
                rows.append((origin, step, d, target, end))
                quantiles.append(predicted[s, d])
        if progress:
            progress(number, len(origins))
    columns = list(zip(*rows, strict=True))
    return Forecasts(
        np.array(columns[0]),
        np.array(columns[1]),
        np.array(columns[2]),
        np.array(columns[3]),
        np.array(columns[4], dtype="datetime64[D]"),
        np.array(quantiles),
    )


def in_period(forecasts: Forecasts, period: str) -> np.ndarray[tuple[int], np.dtype[np.bool_]]:
    first, last = (np.datetime64(day) for day in PERIODS[period])
    keep: np.ndarray[tuple[int], np.dtype[np.bool_]] = (forecasts.target_end >= first) & (
        forecasts.target_end <= last
    )
    return keep


def truth_rate(data: Data, forecasts: Forecasts, *, open_holdout: bool = False) -> Floats:
    """The true rate for each row, NaN if there is no trusted value."""
    sealed = forecasts.target_end >= np.datetime64(FIRST_BULLETIN_WEEK)
    if sealed.any() and not open_holdout:
        raise SealedHoldout("These forecasts reach 2026. Score them only with the hold-out opened")
    cases = [
        t.cases if (t := data.truth.get((int(w), DISTRICTS[d]))) else np.nan
        for w, d in zip(forecasts.target_week, forecasts.district, strict=True)
    ]
    one = np.zeros((len(cases), len(DISTRICTS)))
    one[np.arange(len(cases)), forecasts.district] = cases
    truth: Floats = rate(one)[np.arange(len(cases)), forecasts.district]
    return truth


@dataclass(frozen=True)
class Summary:
    step: int
    weeks: int
    wis: float
    mae: float
    rmse: float
    mase: float
    coverage: dict[float, float]
    width: dict[float, float]  # mean width of each range, per 100,000


def mase_scale(data: Data, before: date) -> Floats:
    """Per district: mean absolute 52-week change of the true rate before a period.

    This is the in-sample error of seasonal-naive. MASE divides each absolute
    error by it, so a model that does no better than last year scores about 1.
    """
    weeks = [w for w in range(len(data.calendar)) if data.calendar.days(w)[1] < before]
    cases = [
        [t.cases if (t := data.truth.get((w, name))) else np.nan for name in DISTRICTS]
        for w in weeks
    ]
    rates = rate(np.array(cases, dtype=float))
    scale: Floats = np.nanmean(np.abs(rates[52:] - rates[:-52]), axis=0)
    return scale


def summarise(forecasts: Forecasts, truth: Floats, scale: Floats | None = None) -> list[Summary]:
    """Average over districts within each target week first, then over weeks.

    MASE needs `scale` from `mase_scale`; without it MASE is NaN.
    """
    scores = wis(forecasts.quantiles, truth)
    error = forecasts.quantiles[:, len(QUANTILES) // 2] - truth
    results = []
    for step in sorted(set(forecasts.step.tolist())):
        rows = (forecasts.step == step) & np.isfinite(truth)
        weeks = sorted(set(forecasts.target_week[rows].tolist()))

        def per_week(values: Floats, rows: np.ndarray = rows, weeks: list[int] = weeks) -> float:
            return float(
                np.mean([values[rows & (forecasts.target_week == w)].mean() for w in weeks])
            )

        results.append(
            Summary(
                step=step,
                weeks=len(weeks),
                wis=per_week(scores),
                mae=per_week(np.abs(error)),
                rmse=float(np.sqrt(per_week(error**2))),
                mase=per_week(np.abs(error) / scale[forecasts.district])
                if scale is not None
                else float("nan"),
                coverage={
                    level: per_week(covered(forecasts.quantiles, truth, level))
                    for level in (0.5, 0.8, 0.95)
                },
                width={
                    level: per_week(forecasts.quantiles[:, high] - forecasts.quantiles[:, low])
                    for level, (low, high) in RANGES.items()
                },
            )
        )
    return results


def file_name(
    model: str, delay: Delay, period: str, steps: Sequence[int] = STEPS, variant: str | None = None
) -> str:
    only = "" if tuple(steps) == STEPS else "-step" + "-".join(map(str, steps))
    kind = f"-{variant}" if variant else ""
    return f"{model}-{delay.name.lower()}-{period}{only}{kind}.csv"


def write(path: Path, forecasts: Forecasts, data: Data) -> None:
    """Save forecasts without outcomes, so the file reveals nothing about the hold-out."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(
            ("issued", "step", "district", "target_week_end", *(f"q{q}" for q in QUANTILES))
        )
        for i in range(len(forecasts.step)):
            writer.writerow(
                (
                    data.calendar.issue_time(int(forecasts.origin[i])).isoformat(),
                    int(forecasts.step[i]),
                    DISTRICTS[forecasts.district[i]],
                    str(forecasts.target_end[i]),
                    *(f"{q:.4f}" for q in forecasts.quantiles[i]),
                )
            )

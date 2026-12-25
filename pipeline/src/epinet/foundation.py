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
from datetime import date, datetime
from pathlib import Path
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


# Fine-tuning (plan, section 5): one model for the development period and one
# for the hold-out. The plan says weeks to the end of 2019 and of 2025. To keep
# every scored forecast free of later data, each model is trained on what was
# published by the issue time of the first forecast scored in its period (about
# 7 weeks earlier). Start-up forecasts made before that, used only to prepare
# calibration and never scored, come from the original Chronos-2. The settings
# are the library's defaults, fixed before looking, so nothing is tuned.
FINE_TUNE_PERIODS = {"development": date(2020, 1, 1), "holdout": date(2025, 12, 29)}
FINE_TUNE_STEPS = 1000
FINE_TUNE_LEARNING_RATE = 1e-6
FINE_TUNE_BATCH = 256
# The hold-out model reads 984 weeks against 671 and needs more memory than a
# 15 GB T4 has, so each step's 256 series are taken in 2 halves of 128 and
# their gradients added: the same learning, with half the memory.
FINE_TUNE_SPLITS = {"development": 1, "holdout": 2}
LONGEST_STEP = 7


def trained_at(data: Data, period: str) -> datetime:
    """The issue time of the first forecast scored in the period."""
    first = min(
        w
        for w in range(len(data.calendar))
        if data.calendar.days(w)[1] >= FINE_TUNE_PERIODS[period]
    )
    return data.calendar.issue_time(first - LONGEST_STEP)


def fine_tune_series(data: Data, period: str) -> Floats:
    """Weeks x districts of rates as known at `trained_at`."""
    when = trained_at(data, period)
    return context(data.as_of(when), when)


def fine_tune(series: Floats, out: Path, work: Path, splits: int = 1) -> None:
    """Fine-tune Chronos-2 on these series (all weights) and save it in `out`."""
    import torch
    from chronos import Chronos2Pipeline

    if not torch.cuda.is_available():
        raise SystemExit("No GPU. Switch the runtime to a GPU first.")
    base = Chronos2Pipeline.from_pretrained(CHRONOS, device_map="cuda")
    inputs = [torch.tensor(series[:, d], dtype=torch.float32) for d in range(series.shape[1])]
    tuned = base.fit(
        inputs,
        prediction_length=7,
        finetune_mode="full",
        learning_rate=FINE_TUNE_LEARNING_RATE,
        num_steps=FINE_TUNE_STEPS,
        batch_size=FINE_TUNE_BATCH // splits,
        gradient_accumulation_steps=splits,
        output_dir=str(work),
        seed=0,
        report_to="none",
    )
    tuned.save_pretrained(str(out))
    # Free the GPU, so another model can be trained in the same process.
    del base, tuned
    import gc

    gc.collect()
    torch.cuda.empty_cache()


def checkpoint_name(period: str) -> str:
    return f"chronos-2-ft-{period}"


class Chronos2FineTuned(Chronos2):
    """Chronos-2 fine-tuned on data published before the period it forecasts.

    A backtest of one period uses only that period's model (plan, section 5).
    """

    base_name = "chronos-2-ft"

    def __init__(self, models: Path, period: str, calibration: Calibration = "none") -> None:
        if period not in FINE_TUNE_PERIODS:
            raise SystemExit(f"Chronos-2 is fine-tuned only for {', '.join(FINE_TUNE_PERIODS)}.")
        super().__init__(calibration)
        self.models = models
        self.period = period
        self.loaded: str | None = None

    def forecast(self, past: Data, when: datetime, steps: Sequence[int]) -> Floats:
        # The period's model once all its training data was published; before
        # that (start-up forecasts for calibration only), the original Chronos-2.
        wanted = self.period if trained_at(past, self.period) <= when else "original"
        if wanted != self.loaded:
            import torch
            from chronos import Chronos2Pipeline

            device = "cuda" if torch.cuda.is_available() else "cpu"
            path = CHRONOS if wanted == "original" else str(self.models / checkpoint_name(wanted))
            if wanted != "original" and not Path(path).exists():
                raise SystemExit(f"Fine-tuned model missing: {path}")
            self.model = Chronos2Pipeline.from_pretrained(path, device_map=device)
            self.loaded = wanted
        return super().forecast(past, when, steps)


def write_series(path: Path, series: dict[str, Floats]) -> None:
    """Save training series: one row per period and week, one column per district."""
    import csv

    from epinet.vintages import DISTRICTS

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(("period", *DISTRICTS))
        for period, values in series.items():
            for row in values:
                writer.writerow((period, *(f"{v:.6f}" for v in row)))


def read_series(path: Path) -> dict[str, Floats]:
    import csv

    rows: dict[str, list[list[float]]] = {}
    with path.open(encoding="utf-8") as handle:
        reader = csv.reader(handle)
        next(reader)
        for period, *values in reader:
            rows.setdefault(period, []).append([float(v) for v in values])
    return {period: np.array(values) for period, values in rows.items()}

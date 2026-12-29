"""The final test on the sealed 2026 weeks, and its rehearsal on 2025.

One place holds everything the locked plan asks for (docs/analysis-plan.md,
sections 5 to 7), so that nothing is forgotten on the day. Three stages:

1. `forecast` freezes a copy of the input tables and makes every forecast from
   it. The hourly collector cannot change the inputs half way. No outcome is
   joined to any forecast, so this stage reveals nothing.
2. `check` proves that every forecast and every outcome is there. It counts
   outcomes but never compares them with forecasts.
3. `score` prints every result. For the hold-out it is the only way to open the
   sealed weeks, and it writes down when and with which code that happened.

The rehearsal runs the same three stages on the 52 weeks of 2025, which were
scored before as part of the development period.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from importlib import metadata
from pathlib import Path

import numpy as np

from epinet import backtest, build_cases
from epinet.vintages import CLIMATE, DISTRICTS, ERA5_DELAY, Data, Delay

PERIODS = ("rehearsal", "holdout")
PHRASE = "I understand this is done once"
FOREST = "forest-5-third"
STEP_6 = (backtest.PRIMARY_STEP,)
# What the models need: the name to import, and the name of the installed package.
PACKAGES = {
    "chronos": "chronos-forecasting",
    "lightgbm": "lightgbm",
    "numpy": "numpy",
    "quantile_forest": "quantile-forest",
    "scipy": "scipy",
    "sklearn": "scikit-learn",
    "statsmodels": "statsmodels",
    "timesfm": "timesfm",
    "torch": "torch",
}


@dataclass(frozen=True)
class Run:
    model: str
    delay: Delay = Delay.TWO_MISSING
    steps: tuple[int, ...] = backtest.STEPS
    variant: str | None = None

    def file(self, period: str) -> str:
        return backtest.file_name(self.model, self.delay, period, self.steps, self.variant)

    def command(self, period: str, folder: Path, models: Path) -> list[str]:
        """Arguments for `epinet`, to make this run's forecasts without scoring them."""
        words = ["--data-dir", str(folder), "backtest", "--model", self.model]
        words += ["--period", period, "--delay", str(self.delay), "--no-score"]
        words += ["--models-dir", str(models)]
        if self.steps != backtest.STEPS:
            words += ["--steps", *map(str, self.steps)]
        if self.variant:
            words += ["--variant", self.variant]
        return words


_FOUNDATION = (
    "chronos-2",
    "chronos-2-calibrated",
    "chronos-2-ft",
    "chronos-2-ft-calibrated",
    "timesfm-2.5",
    "timesfm-2.5-calibrated",
)
# Two lanes, run side by side: the forests use about half of the processor.
FORESTS = (
    Run(FOREST),
    Run(FOREST, Delay.ONE_MISSING),
    Run(FOREST, Delay.REAL),
    Run(f"{FOREST}-none"),
    Run(f"{FOREST}-no-climate"),
    Run(f"{FOREST}-indices"),
    Run(f"{FOREST}-pooled"),
    Run(f"{FOREST}-rate", steps=STEP_6),
    Run(FOREST, steps=STEP_6, variant="doubtful"),
    Run(FOREST, steps=STEP_6, variant="rescaled"),
)
OTHERS = (
    Run("persistence"),
    Run("seasonal-naive"),
    Run("seasonal-naive", Delay.ONE_MISSING),
    Run("seasonal-naive", Delay.REAL),
    Run("seasonal-naive", steps=STEP_6, variant="doubtful"),
    Run("seasonal-naive", steps=STEP_6, variant="rescaled"),
    Run("negative-binomial"),
    *(Run(m, delay) for delay in (Delay.TWO_MISSING, Delay.ONE_MISSING) for m in _FOUNDATION),
    Run("lightgbm-15-0.05"),
    Run("sarima"),
    Run("sarima", Delay.ONE_MISSING),
    Run("sarima", Delay.REAL),
)
RUNS = (*FORESTS, *OTHERS)


def fingerprint(folder: Path) -> dict[str, str]:
    """SHA-256 of the frozen tables and of the code, to notice any change between stages."""
    code = hashlib.sha256()
    for path in sorted(Path(__file__).parent.rglob("*.py")):
        code.update(path.read_bytes().replace(b"\r\n", b"\n"))
    found = {"code": code.hexdigest()}
    for path in sorted((folder / "processed").glob("*.csv")):
        found[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return found


def package_versions() -> dict[str, str]:
    """Load every package the models need, and return their versions.

    An extra can be missing without a sound: a plain `uv sync` removes it. Then every run of
    a lane fails one after the other. A separate process loads them, so that this one, which
    lives as long as its lane, stays small.
    """
    words = [sys.executable, "-c", f"import {', '.join(PACKAGES)}"]
    loaded = subprocess.run(words, capture_output=True, text=True)
    if loaded.returncode:
        lines = loaded.stderr.strip().splitlines() or ["no message"]
        raise SystemExit(
            f"A package does not load: {lines[-1]}\n"
            "Run: uv sync --locked --inexact --extra models --extra foundation"
        )
    return {package: metadata.version(package) for package in PACKAGES.values()}


def freeze(processed: Path, folder: Path, period: str, now: datetime) -> None:
    """Copy the input tables once. Later calls check that nothing changed since."""
    record = folder / "frozen.json"
    packages = package_versions()
    if record.exists():
        # The first rehearsal did not record its packages.
        before = json.loads(record.read_text(encoding="utf-8")).get("packages", packages)
        if other := sorted(k for k in packages if before.get(k) != packages[k]):
            was = ", ".join(f"{k} (was {before.get(k)}, now {packages[k]})" for k in other)
            raise SystemExit(f"Packages changed since the first forecast: {was}.")
        if changed := changes(folder):
            raise SystemExit(
                f"Changed since the first forecast: {', '.join(changed)}. Forecasts from "
                f"different code or data must not be mixed. Move {folder} away to start again."
            )
        return
    shutil.copytree(processed, folder / "processed")
    content = {
        "period": period,
        "frozen": now.isoformat(timespec="seconds"),
        "python": sys.version.split()[0],
        "packages": packages,
        "sha256": fingerprint(folder),
    }
    record.write_text(json.dumps(content, indent=1) + "\n", encoding="utf-8")


def changes(folder: Path) -> list[str]:
    """Names of what differs from the frozen record."""
    before = json.loads((folder / "frozen.json").read_text(encoding="utf-8"))["sha256"]
    after = fingerprint(folder)
    return sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))


def weeks_of(data: Data, period: str) -> list[int]:
    first, last = backtest.PERIODS[period]
    return [w for w in range(len(data.calendar)) if first <= data.calendar.days(w)[1] <= last]


def data_problems(data: Data, period: str) -> list[str]:
    """What is missing in the inputs. Counts outcomes; never looks at their values."""
    weeks = weeks_of(data, period)
    problems = []
    if len(weeks) != 52:
        problems.append(f"{len(weeks)} weeks in the period instead of 52")
    for week in weeks:
        known = sum((week, name) in data.truth for name in DISTRICTS)
        # Doubtful history values have no outcome on purpose, and a whole week can be doubtful
        # (the week ending 14 February 2025 repeats the week before). Its raw counts exist.
        reported = len({c.district for c in data.cases if c.week == week})
        if (known if period == "holdout" else reported) < len(DISTRICTS):
            end = data.calendar.days(week)[1]
            problems.append(f"week ending {end}: outcomes for {known} of {len(DISTRICTS)}")
    if weeks:
        needed = (data.calendar.issue_time(weeks[-1]) - ERA5_DELAY).date()
        era5 = data.climate.values[:, :, CLIMATE.index("rain_era5_mm")]
        full = np.flatnonzero(np.isfinite(era5).all(axis=1))
        newest = data.climate.first_day + timedelta(days=int(full[-1]))
        if newest < needed:
            problems.append(f"climate ends on {newest}, needed to {needed}: run climate-build")
    return problems


def forecast_problems(found: backtest.Forecasts, data: Data, run: Run, period: str) -> list[str]:
    """Rows that are missing, doubled or not numbers in one saved file."""
    problems = []
    if not np.isfinite(found.quantiles).all():
        problems.append("some quantiles are not numbers")
    wanted = {(w, d) for w in weeks_of(data, period) for d in range(len(DISTRICTS))}
    for step in run.steps:
        at = found.step == step
        rows = list(zip(found.target_week[at].tolist(), found.district[at].tolist(), strict=True))
        # With real upload times two issue weeks can reach the same week at one
        # step, or none can, because the number of missing weeks changes.
        if run.delay is Delay.REAL:
            continue
        if len(rows) != len(set(rows)):
            problems.append(f"step {step}: the same week twice")
        if missing := wanted - set(rows):
            problems.append(f"step {step}: {len(missing)} of {len(wanted)} rows missing")
    if set(found.step.tolist()) != set(run.steps):
        problems.append("steps missing")
    return problems


def by_horizon(found: backtest.Forecasts) -> backtest.Forecasts:
    """Number the rows by h, weeks after the issue week, instead of by step.

    With real upload times the number of missing weeks changes, so one step is
    not always the same distance from the day the forecast was issued.
    """
    ahead = replace(found, step=found.target_week - found.origin)
    return ahead.subset((ahead.step >= 1) & (ahead.step <= 5))


def real_uploads_only(found: backtest.Forecasts, data: Data) -> backtest.Forecasts:
    """Keep forecasts issued once upload times were real (from 31 May 2026)."""
    first = data.calendar.index(build_cases.FIRST_REAL_UPLOAD)
    return found.subset(found.origin >= first)


def record_opening(folder: Path, reason: str, now: datetime | None = None) -> None:
    """Write down that the hold-out was opened. A second time needs a reason."""
    path = folder / "opened.json"
    earlier = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    if earlier and not reason:
        raise SystemExit(
            f"The hold-out was already opened on {earlier[0]['opened']}. The results are in "
            f"{folder}. To print them again, give --again and a reason; it is recorded."
        )
    now = now or datetime.now(UTC)
    entry = {"opened": now.isoformat(timespec="seconds"), "reason": reason or "final test"}
    entry |= {"code": fingerprint(folder)["code"]}
    path.write_text(json.dumps([*earlier, entry], indent=1) + "\n", encoding="utf-8")

"""Live weekly forecasts: section 8 of docs/analysis-plan.md.

Each Tuesday at noon Sri Lanka time the main model forecasts from what had
been published by then (real upload times). The file is committed before the
bulletin of its first target week appears. A week that is too late is listed
as missed and never filled in later. Nothing here compares a forecast with
what happened: live scores wait until the hold-out has been scored.
"""

from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

from epinet import backtest
from epinet.backtest import Forecaster, Forecasts
from epinet.scoring import QUANTILES
from epinet.vintages import DISTRICTS, Data

MODEL = "forest-5-third"
# Raise this when the model or its inputs change; each version is scored apart.
VERSION = 1
MISSED = "missed.csv"


def latest_origin(data: Data, now: datetime) -> int:
    """The newest week whose issue time has passed."""
    week = len(data.calendar) - 1
    while data.calendar.issue_time(week + 1) <= now:
        week += 1
    while data.calendar.issue_time(week) > now:
        week -= 1
    return week


def first_target(data: Data, origin: int) -> int:
    """The week that step 1 forecasts from this issue time."""
    when = data.calendar.issue_time(origin)
    return data.known_at(when).newest_week + 1


def too_late(data: Data, origin: int, now: datetime) -> bool:
    """True once a count for the first target week has been published."""
    return data.known_at(now).newest_week >= first_target(data, origin)


def make(model: Forecaster, data: Data, origin: int) -> Forecasts:
    """Replay the weeks the model needs for calibration, then keep the newest only."""
    warmup = getattr(model, "warmup_weeks", 0)
    start = origin - max(backtest.STEPS) - warmup if warmup else origin
    forecasts = backtest.run(model, data, range(start, origin + 1))
    newest: Forecasts = forecasts.subset(forecasts.origin == origin)
    return newest


def path_for(folder: Path, data: Data, origin: int) -> Path:
    return folder / f"{data.calendar.issue_time(origin).date().isoformat()}.csv"


def write(path: Path, forecasts: Forecasts, data: Data, made: datetime) -> None:
    """Save one week's forecast. An existing file is never replaced."""
    if path.exists():
        raise FileExistsError(f"{path} exists. A published forecast is never changed")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(
            (
                "issued",
                "made",
                "model",
                "version",
                "step",
                "district",
                "target_week_start",
                "target_week_end",
                *(f"q{q}" for q in QUANTILES),
            )
        )
        for i in range(len(forecasts.step)):
            week = int(forecasts.target_week[i])
            start, end = data.calendar.days(week)
            writer.writerow(
                (
                    data.calendar.issue_time(int(forecasts.origin[i])).isoformat(),
                    made.isoformat(timespec="seconds"),
                    MODEL,
                    VERSION,
                    int(forecasts.step[i]),
                    DISTRICTS[forecasts.district[i]],
                    start.isoformat(),
                    end.isoformat(),
                    *(f"{q:.4f}" for q in forecasts.quantiles[i]),
                )
            )


def record_missed(folder: Path, data: Data, origin: int, reason: str) -> bool:
    """Add a week to the missed list once. Returns False if it was already there."""
    path = folder / MISSED
    issued = data.calendar.issue_time(origin).isoformat()
    if issued in _listed(folder):
        return False
    new = not path.exists()
    folder.mkdir(parents=True, exist_ok=True)
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        if new:
            writer.writerow(("issued", "reason"))
        writer.writerow((issued, reason))
    return True


def due(folder: Path, data: Data, origin: int) -> bool:
    """True while this week has neither a forecast nor a missed row."""
    return not _done(folder, data, origin, _listed(folder))


def gaps(folder: Path, data: Data, origin: int) -> list[int]:
    """Issue weeks since the first live forecast that have neither a file nor a missed row."""
    files = sorted(folder.glob("????-??-??.csv"))
    if not files:
        return []
    listed = _listed(folder)
    first = datetime.fromisoformat(files[0].stem).date()
    weeks = [w for w in range(origin) if data.calendar.issue_time(w).date() > first]
    return [w for w in weeks if not _done(folder, data, w, listed)]


def _listed(folder: Path) -> set[str]:
    """Issue times in the missed list."""
    path = folder / MISSED
    if not path.exists():
        return set()
    with path.open(encoding="utf-8", newline="") as handle:
        return {row["issued"] for row in csv.DictReader(handle)}


def _done(folder: Path, data: Data, origin: int, listed: set[str]) -> bool:
    return path_for(folder, data, origin).exists() or (
        data.calendar.issue_time(origin).isoformat() in listed
    )

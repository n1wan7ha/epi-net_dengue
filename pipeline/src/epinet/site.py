"""The data file behind the public web app (Track A): one JSON file per week.

It holds the newest live forecast in cases, each district's chance of an
outbreak in each forecast week, and the official bulletin counts of 2026.
Official counts stop at the forecast's newest week: the app never shows a
forecast next to the real count of the same week before the hold-out is
scored (docs/analysis-plan.md, section 6). History weeks before 2026 come
from another source with its own licence, so they are not published.
"""

from __future__ import annotations

import csv
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np

from epinet import reporting
from epinet.features import POPULATION
from epinet.reference import districts
from epinet.scoring import QUANTILES
from epinet.vintages import DISTRICTS, FIRST_BULLETIN_WEEK, Data

SCHEMA = 1


def week_index(data: Data, end: date) -> int:
    """The calendar number of a week, also for weeks after the data."""
    last = len(data.calendar) - 1
    newest = data.calendar.days(last)[1]
    if end <= newest:
        return data.calendar.index(end)
    return last + (end - newest).days // 7


def read_forecast(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def build(data: Data, rows: list[dict[str, str]]) -> dict[str, Any]:
    """Everything the app shows, from one forecast file."""
    issued = datetime.fromisoformat(rows[0]["issued"])
    known = data.known_at(issued)
    newest = known.newest_week
    by_district: dict[str, list[dict[str, str]]] = {name: [] for name in DISTRICTS}
    for row in rows:
        by_district[row["district"]].append(row)

    ends = sorted({date.fromisoformat(r["target_week_end"]) for r in rows})
    weeks = np.array([week_index(data, end) for end in ends])
    lines = reporting.thresholds(data, weeks, "75th percentile")
    # IFRC's dengue early-action trigger for a district (sEAP2024LK01, p. 8): cases above
    # 1.5 times its average. The protocol does not define the average; we use the plan's
    # second outbreak rule: the mean of the same weeks in earlier years, at least 5 cases.
    ifrc = reporting.thresholds(data, weeks, "1.5 times usual")
    ifrc_newest = reporting.thresholds(data, np.array([newest]), "1.5 times usual")[0]

    official_weeks = [
        w for w in range(newest + 1) if data.calendar.days(w)[0] >= FIRST_BULLETIN_WEEK
    ]
    out = []
    for d, name in enumerate(DISTRICTS):
        info = districts()[name]
        scale = POPULATION[d] / 100_000
        forecast = []
        for row in sorted(by_district[name], key=lambda r: int(r["step"])):
            rates = np.array([float(row[f"q{q}"]) for q in QUANTILES])
            at = ends.index(date.fromisoformat(row["target_week_end"]))
            chance = reporting.chance_above(rates[None, :], lines[at : at + 1, d])[0]
            ifrc_chance = reporting.chance_above(rates[None, :], ifrc[at : at + 1, d])[0]
            forecast.append(
                {
                    "step": int(row["step"]),
                    "week_start": row["target_week_start"],
                    "week_end": row["target_week_end"],
                    "cases": [round(float(r) * scale, 1) for r in rates],
                    "outbreak_chance": None if np.isnan(chance) else round(float(chance), 3),
                    # The line the chance is measured against: an unusually high week has
                    # more cases than this (earlier years' 75th percentile, at least 5).
                    "usual": None if np.isnan(line := lines[at, d]) else round(line * scale, 1),
                    # IFRC district trigger, for the demo's comparison panel.
                    "ifrc_line": None if np.isnan(i := ifrc[at, d]) else round(i * scale, 1),
                    "ifrc_chance": None if np.isnan(ifrc_chance) else round(float(ifrc_chance), 3),
                }
            )
        official = [
            {
                "week_end": data.calendar.days(w)[1].isoformat(),
                "cases": None if np.isnan(c := known.cases[w, d]) else int(c),
            }
            for w in official_weeks
        ]
        out.append(
            {
                "code": info.code,
                "name": {"en": info.name, "si": info.name_si, "ta": info.name_ta},
                "province": info.province,
                "population": info.population_2024,
                "official": official,
                # The IFRC line for the newest reported week, to compare with its count.
                "ifrc_newest_line": None
                if np.isnan(ifrc_newest[d])
                else round(float(ifrc_newest[d]) * scale, 1),
                "forecast": forecast,
            }
        )
    return {
        "schema": SCHEMA,
        "issued": rows[0]["issued"],
        "made": rows[0]["made"],
        "model": rows[0]["model"],
        "version": int(rows[0]["version"]),
        "quantiles": list(QUANTILES),
        "newest_official_week_end": data.calendar.days(newest)[1].isoformat(),
        "districts": out,
    }


def problems(content: dict[str, Any]) -> list[str]:
    """What is wrong with a data file. An empty list means it may be published.

    The numbers are only checked, never corrected (docs/decisions/0002).
    """
    found: list[str] = []
    codes = [d["code"] for d in content["districts"]]
    if sorted(codes) != sorted(info.code for info in districts().values()):
        found.append(f"expected each of the {len(DISTRICTS)} districts once, found {len(codes)}")
    newest = date.fromisoformat(content["newest_official_week_end"])
    if newest >= datetime.fromisoformat(content["issued"]).date():
        found.append("the newest official week ends after the forecast was issued")
    steps = {tuple(f["step"] for f in d["forecast"]) for d in content["districts"]}
    if len(steps) != 1 or not all(steps):
        found.append("the districts do not have the same forecast weeks")

    for d in content["districts"]:
        name = d["name"]["en"]
        counts = [o["cases"] for o in d["official"] if o["cases"] is not None]
        if any(c < 0 for c in counts):
            found.append(f"{name}: an official count is below zero")
        if d["official"] and d["official"][-1]["week_end"] != newest.isoformat():
            found.append(f"{name}: official counts do not end at the newest official week")
        end = newest
        for f in d["forecast"]:
            where = f"{name}, week ending {f['week_end']}"
            start = end + timedelta(days=1)
            end = date.fromisoformat(f["week_end"])
            if date.fromisoformat(f["week_start"]) != start or end - start != timedelta(days=6):
                found.append(f"{where}: does not follow the week before it")
            cases = np.array(f["cases"], dtype=float)
            if len(cases) != len(QUANTILES) or not np.isfinite(cases).all():
                found.append(f"{where}: a forecast value is missing")
            elif cases[0] < 0 or (np.diff(cases) < 0).any():
                found.append(f"{where}: the ranges are out of order or below zero")
            chance = f["outbreak_chance"]
            if chance is not None and not 0 <= chance <= 1:
                found.append(f"{where}: the chance is not between 0 and 1")
    return found


def write(path: Path, content: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(content, ensure_ascii=False, separators=(",", ":"))
    path.write_text(text + "\n", encoding="utf-8", newline="\n")

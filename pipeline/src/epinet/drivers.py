"""What pushed each live forecast up or down: SHAP values by input group.

For one live forecast file this refits the main model's forest exactly as the
live run had it (same data, same refit date, same seed) and splits each
district's predicted growth into one part per input group (see explain.py).
The check that it is the same forest: its median must be one of the file's
quantiles. Calibration moves only the ranges, so the median is usually the
file's median; when it narrows the 50% range past the median, sorting puts the
same value in a neighbouring place.

The parts are on the log scale of the forecast, log(1 + rate). A part of +0.10
means "about 10% higher than without this input" (exp(0.10) = 1.105). Nothing
here looks at what happened after the forecast, so it is safe before the
hold-out is scored.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import numpy as np

from epinet import backtest, explain, live
from epinet.forest import Forest
from epinet.models import _current, _due
from epinet.reference import districts as reference_districts
from epinet.scoring import QUANTILES
from epinet.vintages import DISTRICTS, Data

SCHEMA = 1
MEDIAN = "q0.5"
QUANTILE_COLUMNS = tuple(f"q{q}" for q in QUANTILES)


def fitted_at(data: Data, origin: int) -> datetime:
    """When the live run last refitted its forests before this origin.

    `live.make` replays from `origin - max(STEPS) - warmup` and the forest refits
    when 4 weeks have passed since its last fit, so we walk the same issue times.
    """
    start = origin - max(backtest.STEPS) - Forest.warmup_weeks
    last: datetime | None = None
    for week in range(start, origin + 1):
        when = data.calendar.issue_time(week)
        if _due(last, when):
            last = when
    assert last is not None
    return last


def build(data: Data, rows: list[dict[str, str]]) -> dict[str, Any]:
    issued = datetime.fromisoformat(rows[0]["issued"])
    if rows[0]["model"] != live.MODEL:
        raise ValueError(f"Drivers are made for {live.MODEL}, not {rows[0]['model']}")
    origin = live.latest_origin(data, issued)
    if data.calendar.issue_time(origin) != issued:
        raise ValueError(f"{issued} is not an issue time")
    fit = fitted_at(data, origin)
    steps = sorted({int(r["step"]) for r in rows})
    published = {
        (int(r["step"]), r["district"]): np.array([float(r[c]) for c in QUANTILE_COLUMNS])
        for r in rows
    }

    per_step = []
    worst = 0.0
    model = Forest(5, "third")
    for step in steps:
        forest, fill = model._fit(data.as_of(fit), fit, step)
        result = explain.explain_fitted(forest, fill, model.columns, data, [issued], step)
        current = _current(data.as_of(issued), issued, step)
        chosen = current.inputs[:, model.columns]
        inputs = np.where(np.isfinite(chosen), chosen, fill)
        # Same forest as the live run? Its median, back in cases per 100,000, must be one
        # of the file's quantiles (see the top of this file).
        medians = np.maximum(
            np.expm1(current.base + np.asarray(forest.predict(inputs, quantiles=[0.5])).ravel()),
            0,
        )
        groups = [explain.group_of(n) for n in result.names]
        missing = ~np.isfinite(chosen)  # filled with the training median, like the live run
        districts = []
        for d, name in enumerate(DISTRICTS):
            worst = max(worst, float(np.abs(published[(step, name)] - medians[d]).min()))
            parts = {
                g: round(float(result.values[d, [x == g for x in groups]].sum()), 4)
                for g in explain.GROUPS
                if g in groups
            }
            districts.append(
                {
                    "district": name,
                    "code": reference_districts()[name].code,
                    "predicted": round(float(result.predicted[d]), 4),
                    "groups": parts,
                    # Groups with an input not yet published at the issue time: the model
                    # saw a typical value there, so that part says little about this week.
                    "filled": sorted(
                        {g for g, gone in zip(groups, missing[d], strict=True) if gone},
                        key=list(explain.GROUPS).index,
                    ),
                }
            )
        per_step.append(
            {"step": step, "expected": round(result.expected, 4), "districts": districts}
        )
    if worst > 1e-3:
        raise RuntimeError(f"Not the live forest: its median is {worst:.4f} from the file")
    return {
        "schema": SCHEMA,
        "issued": rows[0]["issued"],
        "model": rows[0]["model"],
        "version": int(rows[0]["version"]),
        "fitted": fit.isoformat(),
        "scale": "log(1 + cases per 100,000): +0.1 is about 10% higher",
        "groups": list(explain.GROUPS),
        "steps": per_step,
    }

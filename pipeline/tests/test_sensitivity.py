from pathlib import Path

import numpy as np
import pytest
from conftest import write

from epinet import forest, sensitivity, vintages
from epinet.vintages import DISTRICTS, Data, Delay


def test_the_scale_compares_the_same_days(tmp_path: Path) -> None:
    # Two Saturday-to-Friday history weeks of 70 cases: 10 a day.
    write(
        tmp_path / "history_weekly.csv",
        [
            {"week_start": s, "week_end": e, "unit": "Colombo", "cases": 70, "doubt": ""}
            for s, e in (("2025-01-04", "2025-01-10"), ("2025-01-11", "2025-01-17"))
        ],
    )
    bulletin = {"measure": "weekly", "check": "ok", "unit": "Colombo"}
    write(
        tmp_path / "weekly_cases.csv",
        [
            # Monday 6 to Sunday 12 January: the history has 70 on these days.
            {**bulletin, "week_end": "2025-01-12", "cases": 140, "available_at": "2026-01-01"},
            # Not covered by the history, so left out.
            {**bulletin, "week_end": "2025-01-19", "cases": 999, "available_at": "2026-01-01"},
        ],
    )
    assert sensitivity.history_scale(tmp_path) == pytest.approx({"Colombo": 2.0})


def test_doubtful_values_become_true_values_only_when_asked(processed: Path) -> None:
    usual = vintages.load(processed, Delay.TWO_MISSING)
    kept = vintages.load(processed, Delay.TWO_MISSING, doubtful=True)
    assert (60, "Colombo") not in usual.truth
    assert kept.truth[60, "Colombo"].cases == 0
    assert len(kept.cases) == len(usual.cases)  # features saw them anyway


def test_rescaling_multiplies_only_the_history(processed: Path) -> None:
    usual = vintages.load(processed, Delay.TWO_MISSING)
    scaled = vintages.load(processed, Delay.TWO_MISSING, scale=dict.fromkeys(DISTRICTS, 2.0))
    assert scaled.truth[10, "Gampaha"].cases == 2 * usual.truth[10, "Gampaha"].cases
    last = len(usual.calendar) - 3  # a bulletin week
    assert scaled.truth[last, "Gampaha"].cases == usual.truth[last, "Gampaha"].cases


def test_the_rate_target_forest_runs(data: Data) -> None:
    model = forest.Forest(20, "half", target="rate")
    assert model.name == "forest-20-half-rate"
    when = data.calendar.issue_time(80)
    result = model.forecast(data.as_of(when), when, (1, 6))
    assert result.shape == (2, len(DISTRICTS), 7)
    assert np.all(np.diff(result, axis=-1) >= 0)
    assert np.all(result >= 0)

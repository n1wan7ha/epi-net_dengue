from datetime import date
from pathlib import Path

import numpy as np
import pytest

from epinet import backtest, foundation, scoring
from epinet.features import rate
from epinet.vintages import DISTRICTS, Data, Floats


class Fixed(foundation.Foundation):
    """Stands in for a pretrained model, so the shared part can be tested without a GPU."""

    base_name = "fixed"

    def raw(self, series: Floats, steps: int) -> Floats:
        newest = series[-1][:, None, None]
        spread = np.array([-3.0, -1, -0.5, 0, 0.5, 1, 3])
        return np.broadcast_to(newest + spread, (len(DISTRICTS), steps, 7)).copy()


def test_context_fills_gaps_with_straight_lines(data: Data) -> None:
    when = data.calendar.issue_time(66)
    series = foundation.context(data.as_of(when), when)
    known = rate(data.known_at(when).cases)
    assert series.shape == known.shape
    assert np.isfinite(series).all()
    ok = np.isfinite(known)
    assert series[ok] == pytest.approx(known[ok])


def test_negative_and_crossing_quantiles_are_tidied() -> None:
    tidy = foundation._tidy(np.array([[[-1.0, 3, 2, 4, 5, 6, 7]]]))
    assert tidy.tolist() == [[[0.0, 2, 3, 4, 5, 6, 7]]]


def test_timesfm_columns_follow_its_output() -> None:
    # Output columns: mean, then 10% ... 90%. 2.5% uses 10% and 97.5% uses 90%.
    assert foundation.TIMESFM_COLUMNS[0.025] == foundation.TIMESFM_COLUMNS[0.1] == 1
    assert foundation.TIMESFM_COLUMNS[0.5] == 5
    assert foundation.TIMESFM_COLUMNS[0.975] == foundation.TIMESFM_COLUMNS[0.9] == 9


@pytest.mark.parametrize("calibration", ["none", "district"])
def test_the_shared_part_gives_valid_ranges(data: Data, calibration: str) -> None:
    model = Fixed(calibration)  # type: ignore[arg-type]
    forecasts = backtest.run(model, data, range(50, 70), steps=(1, 6))
    scoring.check_quantiles(forecasts.quantiles)
    assert model.name == ("fixed" if calibration == "none" else "fixed-calibrated")
    if calibration == "none":
        # Uncalibrated output is the raw output, clipped at zero.
        first = forecasts.subset(forecasts.step == 1).quantiles[: len(DISTRICTS)]
        when = data.calendar.issue_time(50)
        newest = foundation.context(data.as_of(when), when)[-1]
        expected = np.maximum(newest[:, None] + np.array([-3.0, -1, -0.5, 0, 0.5, 1, 3]), 0)
        assert first == pytest.approx(expected, abs=1e-9)


def test_training_series_round_trip(tmp_path: Path) -> None:
    series = {"development": np.arange(50.0).reshape(2, 25), "holdout": np.ones((3, 25))}
    path = tmp_path / "series.csv"
    foundation.write_series(path, series)
    back = foundation.read_series(path)
    assert back.keys() == series.keys()
    for period, values in series.items():
        assert back[period] == pytest.approx(values)


def test_fine_tuning_data_ends_before_the_first_scored_forecast(data: Data) -> None:
    when = foundation.trained_at(data, "holdout")
    series = foundation.fine_tune_series(data, "holdout")
    known = data.known_at(when)
    assert len(series) == len(known.cases)
    # The first hold-out week is reached by the longest step from this issue time.
    first = min(
        w for w in range(len(data.calendar)) if data.calendar.days(w)[1] >= date(2025, 12, 29)
    )
    assert when == data.calendar.issue_time(first - 7)
    assert all(v.available_at <= when for v in data.as_of(when).cases)

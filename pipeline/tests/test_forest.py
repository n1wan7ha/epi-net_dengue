from collections.abc import Sequence
from datetime import datetime

import numpy as np
import pytest

from epinet import backtest, forest, scoring
from epinet.vintages import DISTRICTS, Data, Floats

pytest.importorskip("quantile_forest")


def test_the_number_of_trees_the_public_pages_state() -> None:
    assert forest.TREES == 500


def test_correction_by_hand() -> None:
    # Ranges [0, 1]; truths stick out by 0.1, 0.2, ... 0.9, so scores are 0.1 to 0.9.
    ranges = np.tile([0.0, 1.0], (9, 1))
    truth = 1 + np.arange(1, 10) / 10
    # 80% with 9 values: rank ceil(10 * 0.8) = 8, the 8th smallest score.
    assert forest.correction(ranges, truth, 0.8) == pytest.approx(0.8)
    # 95% would need rank 10 of 9: the largest is used.
    assert forest.correction(ranges, truth, 0.95) == pytest.approx(0.9)


def test_a_range_that_was_too_wide_is_narrowed() -> None:
    ranges = np.tile([-1.0, 1.0], (26, 1))
    truth = np.zeros(26)
    assert forest.correction(ranges, truth, 0.5) == pytest.approx(-1.0)


def test_unfinished_forecasts_are_ignored() -> None:
    ranges = np.tile([0.0, 1.0], (3, 1))
    truth = np.array([np.nan, 1.5, np.nan])
    assert forest.correction(ranges, truth, 0.5) == pytest.approx(0.5)
    assert forest.correction(ranges, np.full(3, np.nan), 0.5) == 0


def test_calibration_keeps_the_median_and_the_order() -> None:
    raw = np.tile(np.log1p([1.0, 2, 3, 4, 5, 6, 7]), (len(DISTRICTS), 1))
    past = np.tile(raw, (26, 1, 1))
    truth = np.full((26, len(DISTRICTS)), np.log1p(20.0))
    for how in ("district", "pooled"):
        moved = forest.calibrate(raw, past, truth, how)
        assert moved[:, scoring.MEDIAN] == pytest.approx(raw[:, scoring.MEDIAN])
        assert (np.diff(moved, axis=1) >= 0).all()
        assert (moved[:, -1] >= np.log1p(20.0) - 1e-9).all()  # widened to reach the truth
    assert forest.calibrate(raw, past, truth, "none") is raw


class Recorder(forest.Forest):
    """Checks that calibration only ever sees outcomes published in time."""

    def forecast(self, past: Data, when: datetime, steps: Sequence[int]) -> Floats:
        result = super().forecast(past, when, steps)
        for mine in self.past.values():
            _, truth = mine.finished(past, 100)
            weeks = mine.target_week[-len(truth) :]
            for week, row in zip(weeks, truth, strict=True):
                for name, value in zip(DISTRICTS, row, strict=True):
                    known = past.truth.get((week, name))
                    assert np.isnan(value) == (known is None)
                    if known:
                        assert known.available_at <= when
        return result


def test_forest_gives_calibrated_ordered_ranges(data: Data) -> None:
    model = Recorder(min_leaf=20, share="half")
    forecasts = backtest.run(model, data, range(60, 72), steps=(1, 6))
    scoring.check_quantiles(forecasts.quantiles)
    assert np.isfinite(forecasts.quantiles).all()
    assert len(model.past[1].target_week) == 12


def test_ablations_drop_exactly_one_group(data: Data) -> None:
    from epinet import features

    rows = features.rows_for_step(data, features.snapshots(data, [66]), 6)
    assert rows.inputs.shape[1] == len(features.NAMES)
    full = forest.Forest(5, "third").columns
    no_climate = forest.Forest(5, "third", without="climate").columns
    no_neighbours = forest.Forest(5, "third", without="neighbours").columns
    assert len(full) == len(features.NAMES)
    assert len(full) - len(no_climate) == len(features.CLIMATE_NAMES)
    assert len(full) - len(no_neighbours) == len(features.NEIGHBOUR_NAMES)
    kept = {features.NAMES[i] for i in no_climate}
    assert not kept & set(features.CLIMATE_NAMES)
    assert forest.Forest(5, "third", without="climate").name == "forest-5-third-no-climate"


def test_an_ablated_forest_runs(data: Data) -> None:
    model = forest.Forest(20, "half", without="neighbours")
    forecasts = backtest.run(model, data, range(66, 68), steps=(6,))
    scoring.check_quantiles(forecasts.quantiles)

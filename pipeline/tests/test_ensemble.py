import numpy as np
import pytest

from epinet import backtest, baselines, ensemble, scoring
from epinet.vintages import Data


def test_median_of_three_by_hand() -> None:
    a = np.array([[1.0, 2, 3, 4, 5, 6, 7]])
    b = np.array([[0.0, 4, 5, 6, 9, 9, 9]])
    c = np.array([[2.0, 3, 3, 3, 4, 8, 20]])
    combined = ensemble.median_of([a, b, c])
    assert combined.tolist() == [[1.0, 3, 3, 4, 5, 8, 9]]
    scoring.check_quantiles(combined)  # still ordered


def test_ensemble_runs_its_members(data: Data) -> None:
    members: list[backtest.Forecaster] = [
        baselines.Persistence(),
        baselines.SeasonalNaive(),
        baselines.Persistence(),
    ]
    model = ensemble.Ensemble(members)
    forecasts = backtest.run(model, data, range(60, 63))
    alone = backtest.run(baselines.Persistence(), data, range(60, 63))
    # Two of three members agree, so the median is theirs.
    assert forecasts.quantiles == pytest.approx(alone.quantiles)


def test_combine_keeps_only_rows_every_member_has(data: Data) -> None:
    a = backtest.run(baselines.Persistence(), data, range(60, 64))
    b = backtest.run(baselines.SeasonalNaive(), data, range(61, 64))
    c = backtest.run(baselines.Persistence(), data, range(60, 63))
    combined = ensemble.combine([a, b, c])
    assert set(combined.target_week.tolist()) <= set(b.target_week.tolist())
    assert set(combined.target_week.tolist()) <= set(c.target_week.tolist())
    # Two Persistence copies outvote seasonal-naive on every shared row.
    assert len(combined.step) == 2 * 7 * 25  # origins 61 and 62 are in all three
    rows = {
        (int(w), int(s), int(d)): q
        for w, s, d, q in zip(a.target_week, a.step, a.district, a.quantiles, strict=True)
    }
    for w, s, d, q in zip(
        combined.target_week, combined.step, combined.district, combined.quantiles, strict=True
    ):
        assert q == pytest.approx(rows[int(w), int(s), int(d)])

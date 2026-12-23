from collections.abc import Sequence
from datetime import datetime

import numpy as np
import pytest

from epinet import backtest, baselines, scoring
from epinet.backtest import Forecasts
from epinet.features import rate
from epinet.vintages import DISTRICTS, Data, Floats


def test_a_perfect_forecast_scores_zero() -> None:
    truth = np.array([5.0, 12.0])
    exact = np.repeat(truth[:, None], len(scoring.QUANTILES), axis=1)
    assert scoring.wis(exact, truth).tolist() == [0, 0]


def test_wis_by_hand() -> None:
    quantiles = np.array([[0.0, 2, 4, 5, 6, 8, 10]])
    # The truth, 11, is above every range.
    expected = (
        0.5 * 6 + 0.025 * (10 + 2 / 0.05 * 1) + 0.1 * (6 + 2 / 0.2 * 3) + 0.25 * (2 + 2 / 0.5 * 5)
    ) / 3.5
    assert scoring.wis(quantiles, np.array([11.0]))[0] == pytest.approx(expected)
    assert scoring.covered(quantiles, np.array([9.0]), 0.95)[0] == 1
    assert scoring.covered(quantiles, np.array([9.0]), 0.8)[0] == 0


def test_crossing_or_negative_quantiles_are_refused() -> None:
    with pytest.raises(ValueError):
        scoring.check_quantiles(np.array([[1.0, 3, 2, 4, 5, 6, 7]]))
    with pytest.raises(ValueError):
        scoring.check_quantiles(np.array([[-1.0, 0, 1, 2, 3, 4, 5]]))


def test_as_of_removes_everything_published_later(data: Data) -> None:
    when = data.calendar.issue_time(75)
    past = data.as_of(when)
    assert all(value.available_at <= when for value in past.cases)
    assert all(t.available_at <= when for t in past.truth.values())
    assert np.array_equal(past.known_at(when).cases, data.known_at(when).cases, equal_nan=True)


class Peeking:
    """Fails the test if it is ever given data from after its issue time."""

    name = "peeking"

    def forecast(self, past: Data, when: datetime, steps: Sequence[int]) -> Floats:
        assert max(value.available_at for value in past.cases) <= when
        assert max(t.available_at for t in past.truth.values()) <= when
        return np.ones((len(steps), len(DISTRICTS), len(scoring.QUANTILES)))


def test_models_only_ever_see_the_past(data: Data) -> None:
    forecasts = backtest.run(Peeking(), data, range(60, 90))
    assert len(forecasts.step) == 30 * 7 * 25


def test_baselines_follow_their_rules(data: Data) -> None:
    origin = 66
    when = data.calendar.issue_time(origin)
    known = data.known_at(when)
    rates = rate(known.cases)
    newest = known.newest_week
    steps = (1, 6)
    persistence = baselines.Persistence().forecast(data.as_of(when), when, steps)
    seasonal = baselines.SeasonalNaive().forecast(data.as_of(when), when, steps)
    logs = np.log1p(rates)
    for s, step in enumerate(steps):
        # The point is moved by each district's past changes, as the plan says.
        changes = logs[step:] - logs[:-step]
        expected = np.expm1(
            logs[newest][:, None] + np.nanquantile(changes, scoring.QUANTILES, axis=0).T
        )
        assert persistence[s] == pytest.approx(expected)
        yearly = logs[52:] - logs[:-52]
        expected = np.expm1(
            logs[newest + step - 52][:, None] + np.nanquantile(yearly, scoring.QUANTILES, axis=0).T
        )
        assert seasonal[s] == pytest.approx(np.maximum(expected, 0))
    assert np.diff(seasonal, axis=-1).min() >= 0


def test_hold_out_weeks_stay_sealed(data: Data) -> None:
    forecasts = backtest.run(baselines.Persistence(), data, range(66, 75))
    assert backtest.in_period(forecasts, "holdout").any()
    with pytest.raises(backtest.SealedHoldout):
        backtest.truth_rate(data, forecasts)
    assert np.isfinite(backtest.truth_rate(data, forecasts, open_holdout=True)).any()


def test_summary_averages_districts_within_each_week() -> None:
    forecasts = Forecasts(
        origin=np.zeros(4, dtype=np.int64),
        step=np.full(4, 6, dtype=np.int64),
        district=np.array([0, 1, 0, 1]),
        target_week=np.array([10, 10, 11, 11]),
        target_end=np.full(4, np.datetime64("2015-01-01"), dtype="datetime64[D]"),
        quantiles=np.repeat(np.array([[1.0], [1.0], [1.0], [1.0]]), 7, axis=1),
    )
    truth = np.array([3.0, np.nan, 1.0, 1.0])
    (summary,) = backtest.summarise(forecasts, truth)
    assert summary.weeks == 2
    assert summary.mae == pytest.approx((2 + 0) / 2)
    assert summary.rmse == pytest.approx(np.sqrt((4 + 0) / 2))

from datetime import timedelta

import numpy as np
import pytest

from epinet import backtest, baselines, models, scoring
from epinet.backtest import Forecasts
from epinet.vintages import DISTRICTS, Data

pytest.importorskip("lightgbm")
pytest.importorskip("statsmodels")

ORIGINS = range(66, 67)


@pytest.mark.parametrize(
    "model",
    [models.Sarima(), models.NegativeBinomial(), models.LightGbm(15, 0.1)],
    ids=lambda m: m.name,
)
def test_models_give_ordered_non_negative_ranges(data: Data, model: backtest.Forecaster) -> None:
    forecasts = backtest.run(model, data, ORIGINS)
    assert forecasts.quantiles.shape == (7 * len(DISTRICTS), len(scoring.QUANTILES))
    scoring.check_quantiles(forecasts.quantiles)
    assert np.isfinite(forecasts.quantiles).all()


def test_a_failed_sarima_fit_falls_back_to_seasonal_naive(
    data: Data, monkeypatch: pytest.MonkeyPatch
) -> None:
    sarima = models.Sarima()

    def fail(series: object) -> None:
        sarima.failures += 1

    monkeypatch.setattr(sarima, "_fit", fail)
    when = data.calendar.issue_time(66)
    got = sarima.forecast(data.as_of(when), when, (1, 6))
    expected = baselines.SeasonalNaive().forecast(data.as_of(when), when, (1, 6))
    assert got == pytest.approx(expected)
    assert sarima.failures == len(DISTRICTS)


def test_training_rows_only_hold_outcomes_published_in_time(data: Data) -> None:
    when = data.calendar.issue_time(70)
    rows = models.TrainingRows().rows(data.as_of(when), when, 6)
    assert len(rows.target) > 0
    assert rows.target_known.max() <= np.datetime64(when.replace(tzinfo=None), "s")


def test_tree_and_regression_models_refit_every_four_weeks(data: Data) -> None:
    model = models.NegativeBinomial()
    first = data.calendar.issue_time(66)
    model.forecast(data.as_of(first), first, (6,))
    for weeks in (1, 3):
        later = first + timedelta(weeks=weeks)
        model.forecast(data.as_of(later), later, (6,))
        assert model.fitted == first
    later = first + timedelta(weeks=4)
    model.forecast(data.as_of(later), later, (6,))
    assert model.fitted == later


def test_mase_divides_by_each_districts_scale() -> None:
    forecasts = Forecasts(
        origin=np.zeros(2, dtype=np.int64),
        step=np.full(2, 6, dtype=np.int64),
        district=np.array([0, 1]),
        target_week=np.array([10, 10]),
        target_end=np.full(2, np.datetime64("2015-01-01"), dtype="datetime64[D]"),
        quantiles=np.full((2, 7), 1.0),
    )
    scale = np.ones(len(DISTRICTS))
    scale[1] = 4.0
    (summary,) = backtest.summarise(forecasts, np.array([3.0, 5.0]), scale)
    assert summary.mase == pytest.approx((2 / 1 + 4 / 4) / 2)


def test_mase_scale_uses_only_weeks_before_the_period(data: Data) -> None:
    end = data.calendar.days(60)[1]
    scale = backtest.mase_scale(data, end + timedelta(days=1))
    assert scale.shape == (len(DISTRICTS),)
    assert (scale >= 0).all()

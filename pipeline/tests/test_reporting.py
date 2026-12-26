import numpy as np
import pytest

from epinet import backtest, baselines, reporting
from epinet.features import POPULATION
from epinet.vintages import DISTRICTS, Data

STEPS = np.array([1.0, 2, 3, 4, 5, 6, 7])  # quantile values for the 7 levels


def test_chance_above_reads_the_quantiles() -> None:
    quantiles = np.tile(STEPS, (5, 1))
    line = np.array([4.0, 1.0, 4.5, 100.0, -1.0])
    assert reporting.chance_above(quantiles, line) == pytest.approx(
        [0.5, 0.975, 1 - (0.5 + 0.5 * 0.25), 0.0, 1.0]
    )


def test_chance_above_continues_past_the_outer_quantiles() -> None:
    # Beyond 0.975 the slope of the last piece (1 per 0.075) goes on to 1 at 7 + 1/3.
    line = np.array([7 + 1 / 6, 1 - 1 / 6])
    assert reporting.chance_above(np.tile(STEPS, (2, 1)), line) == pytest.approx([0.0125, 0.9875])


def test_chance_above_handles_a_forecast_of_zero() -> None:
    zeros = np.zeros((1, 7))
    assert reporting.chance_above(zeros, np.array([0.5])) == pytest.approx([0.0])


def test_average_precision_by_hand() -> None:
    chance = np.array([0.9, 0.8, 0.7, 0.1])
    label = np.array([1.0, 0, 1, 0])
    assert reporting.average_precision(chance, label) == pytest.approx(0.5 * 1 + 0.5 * 2 / 3)
    # When every chance is the same, it is the share of outbreaks: no skill.
    assert reporting.average_precision(np.full(4, 0.3), label) == pytest.approx(0.5)


def test_the_outbreak_line_uses_past_years_at_the_same_time(data: Data) -> None:
    week = len(data.calendar) - 1
    lines = reporting.thresholds(data, np.array([week]), "75th percentile")
    end = np.datetime64(data.calendar.days(week)[1])
    rates = reporting.true_rates(data)
    days = np.array(
        [(end - np.datetime64(data.calendar.days(w)[1])).astype(int) for w in range(week)]
    )
    past = np.abs(days - 365.25) <= 17
    assert past.sum() == 5  # the same week a year ago and 2 either side
    least = 5 / POPULATION * 100_000
    expected = np.maximum(np.nanpercentile(rates[:week][past], 75, axis=0), least)
    assert lines[0] == pytest.approx(expected)
    usual = reporting.thresholds(data, np.array([week]), "1.5 times usual")
    assert usual[0] == pytest.approx(
        np.maximum(1.5 * np.nanmean(rates[:week][past], axis=0), least)
    )
    # The first year has no past year to compare with.
    assert np.isnan(reporting.thresholds(data, np.array([10]), "75th percentile")).all()


def test_detection_scores_a_backtest(data: Data) -> None:
    forecasts = backtest.run(baselines.Persistence(), data, range(60, 66), steps=(1,))
    truth = backtest.truth_rate(data, forecasts)
    for rule in reporting.RULES:
        line = reporting.row_lines(data, forecasts, rule)
        result = reporting.detection(forecasts, truth, line, rule, np.ones(len(truth), bool))
        assert result.rows > 0
        assert 0 <= result.brier <= 1
        assert 0 <= result.share <= 1
    assert len(forecasts.step) == 6 * len(DISTRICTS)


def test_month_profile_counts_misses_by_target_month() -> None:
    q = np.array([[1.0, 2, 3, 4, 5, 6, 7]] * 4)
    ends = np.array(["2024-01-05", "2024-01-12", "2024-01-19", "2024-02-02"], "datetime64[D]")
    found = backtest.Forecasts(
        np.zeros(4, np.int64),
        np.ones(4, np.int64),
        np.zeros(4, np.int64),
        np.arange(4),
        ends,
        q,
    )
    truth = np.array([10.0, 4.5, 1.0, np.nan])
    months = reporting.month_profile(found, truth)
    assert [m.month for m in months] == [1]  # February has no truth
    january = months[0]
    assert january.rows == 3
    assert january.too_low == pytest.approx(2 / 3)
    assert january.above_90 == pytest.approx(1 / 3)
    assert january.below_10 == pytest.approx(1 / 3)

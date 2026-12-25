import math
from pathlib import Path

import numpy as np
import pytest

from epinet import backtest, baselines, significance
from epinet.significance import Result
from epinet.vintages import Data

pytest.importorskip("scipy")


def test_newey_west_without_lags_is_the_variance() -> None:
    d = np.array([1.0, -2, 3, 0.5, -1])
    assert significance.newey_west(d, 0) == pytest.approx(d.var())


def test_newey_west_by_hand_with_one_lag() -> None:
    d = np.array([1.0, 2, 3, 4])
    c = d - d.mean()
    gamma1 = (c[1:] @ c[:-1]) / 4
    assert significance.newey_west(d, 1) == pytest.approx(c @ c / 4 + 2 * 0.5 * gamma1)


def test_diebold_mariano_finds_a_clearly_better_model() -> None:
    rng = np.random.default_rng(0)
    better = rng.normal(-0.5, 1, 300)
    statistic, p = significance.diebold_mariano(better, 6)
    assert statistic < 0
    assert p < 0.01
    _, p_worse = significance.diebold_mariano(-better, 6)
    assert p_worse > 0.99
    _, two = significance.diebold_mariano(-better, 6, two_sided=True)
    assert two == pytest.approx(2 * (1 - p_worse))


def test_small_sample_correction_by_hand() -> None:
    from scipy.stats import t

    d = np.array([-1.0, 0.5, -2, -0.5, 1, -1.5, -1, 0.2, -0.3, -0.8])
    n, h = len(d), 3
    raw = d.mean() / math.sqrt(significance.newey_west(d, h - 1) / n)
    corrected = raw * math.sqrt((n + 1 - 2 * h + h * (h - 1) / n) / n)
    statistic, p = significance.diebold_mariano(d, h)
    assert statistic == pytest.approx(corrected)
    assert p == pytest.approx(t.cdf(corrected, n - 1))


def test_holm_by_hand() -> None:
    results = [Result("x", "wis", 6, 10, 1, 1, 0, p) for p in (0.01, 0.04, 0.03)]
    adjusted = [r.holm_p for r in significance.holm(results)]
    # Sorted 0.01, 0.03, 0.04 times 3, 2, 1 -> 0.03, 0.06, 0.06 (never decreasing).
    assert adjusted == pytest.approx([0.03, 0.06, 0.06])
    assert [r.passed for r in significance.holm(results)] == [True, False, False]


def test_saved_forecasts_read_back_the_same(data: Data, tmp_path: Path) -> None:
    forecasts = backtest.run(baselines.Persistence(), data, range(60, 63))
    path = tmp_path / "f.csv"
    backtest.write(path, forecasts, data)
    back = significance.read(path, data)
    assert np.array_equal(back.origin, forecasts.origin)
    assert np.array_equal(back.step, forecasts.step)
    assert np.array_equal(back.district, forecasts.district)
    assert np.array_equal(back.target_week, forecasts.target_week)
    assert back.quantiles == pytest.approx(forecasts.quantiles, abs=1e-4)


def test_weekly_loss_averages_districts_first(data: Data, tmp_path: Path) -> None:
    forecasts = backtest.run(baselines.Persistence(), data, range(60, 63))
    truth = np.ones(len(forecasts.step))
    truth[0] = np.nan
    weekly = significance.weekly_loss(forecasts, truth, 1, "squared error")
    assert len(weekly) == 3
    rows = (forecasts.step == 1) & np.isfinite(truth)
    first = forecasts.target_week[rows][0]
    keep = rows & (forecasts.target_week == first)
    expected = ((forecasts.quantiles[keep, 3] - 1) ** 2).mean()
    assert weekly[int(first)] == pytest.approx(expected)


def test_bootstrap_and_giacomini_white_find_a_clear_difference() -> None:
    rng = np.random.default_rng(1)
    better = rng.normal(-0.5, 1, 300)
    assert significance.block_bootstrap(better) < 0.01
    assert significance.block_bootstrap(-better) > 0.99
    assert significance.giacomini_white(better, 6) < 0.01


def test_checks_do_not_see_a_difference_in_pure_noise() -> None:
    rng = np.random.default_rng(2)
    noise = rng.normal(0, 1, 300)
    noise -= noise.mean()  # exactly no average difference
    assert 0.3 < significance.block_bootstrap(noise) < 0.7
    assert significance.giacomini_white(noise, 6) > 0.05


def test_bootstrap_is_repeatable() -> None:
    d = np.random.default_rng(3).normal(-0.1, 1, 200)
    assert significance.block_bootstrap(d) == significance.block_bootstrap(d)

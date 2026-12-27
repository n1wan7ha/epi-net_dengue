import numpy as np
import pytest

from epinet import backtest, baselines, registry
from epinet.vintages import Data


@pytest.fixture
def names(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(registry, "MODELS", {"a": ("A", "first"), "b": ("B", "second")})


def test_scores_match_the_backtest_summary(
    data: Data, names: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    f = backtest.run(baselines.Persistence(), data, range(60, 70))
    middle = sorted(set(f.target_week.tolist()))[6:9]  # weeks that every step reaches
    monkeypatch.setattr(registry, "window", lambda data: middle)
    content = registry.build(data, {"a": f, "b": f})
    a, b = content["versions"]
    assert a["wis"] == b["wis"] and a["wis_by_week"] == b["wis_by_week"]
    keep = np.isin(f.target_week, middle) & np.isin(f.step, registry.STEPS)
    chosen = f.subset(keep)
    summary = backtest.summarise(chosen, backtest.truth_rate(data, chosen))
    assert a["wis_by_h"] == [round(s.wis, 4) for s in summary]
    assert len(a["wis_by_week"]) == 3


def test_models_must_cover_the_same_weeks(
    data: Data, names: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    f = backtest.run(baselines.Persistence(), data, range(60, 70))
    monkeypatch.setattr(registry, "window", lambda data: sorted(set(f.target_week.tolist())))
    with pytest.raises(ValueError, match="same weeks"):
        registry.build(data, {"a": f, "b": f.subset(f.origin > 60)})


def test_the_window_stops_before_the_sealed_hold_out() -> None:
    last = backtest.PERIODS["development"][1]
    assert last < backtest.PERIODS["holdout"][1]
    assert registry.CHAMPION in registry.MODELS

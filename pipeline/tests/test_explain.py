import numpy as np
import pytest

from epinet import explain, features
from epinet.vintages import DISTRICTS, Data


def test_every_input_has_a_group() -> None:
    groups = {explain.group_of(name) for name in features.NAMES}
    assert groups == set(explain.GROUPS)
    with pytest.raises(ValueError):
        explain.group_of("unknown")


def test_shap_parts_add_up_to_each_prediction(data: Data) -> None:
    issues = [data.calendar.issue_time(w) for w in (80, 81)]
    result = explain.explain(data, issues[0], issues, step=1)
    assert result.values.shape == (2 * len(DISTRICTS), len(result.names))
    total = result.values.sum(axis=1) + result.expected
    assert np.abs(total - result.predicted).max() < 1e-9
    ranked = explain.by_input(result)
    assert [v for _, v in ranked] == sorted((v for _, v in ranked), reverse=True)
    assert {g for g, _ in explain.by_group(result)} <= set(explain.GROUPS)

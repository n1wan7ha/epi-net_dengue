"""Which inputs move the main model's forecasts: SHAP values (Lundberg et al., 2020).

The forest predicts growth: how far log(1 + rate) in the target week will be
from its mean over the newest 4 weeks. SHAP splits each predicted growth into
one part per input, and the parts add up exactly to the prediction minus the
average one. A large part means that input pushed this forecast up or down.

SHAP explains the forest's central prediction, the average of its trees. The
ranges come from the same trees, so the inputs that move the centre also move
the ranges. SHAP's tree method does not know the quantile forest class, so the
trees are handed to it one by one, each weighted 1/500 as in the forest.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import numpy as np

from epinet import features
from epinet.forest import Forest
from epinet.models import _current
from epinet.vintages import Data, Floats

GROUPS = {
    "own cases": "log_rate_lag",
    "neighbours' cases": "neighbour_log_rate",
    "rain (ERA5-Land)": "rain_era5",
    "temperature": "temperature",
    "humidity": "humidity",
    "rain (CHIRPS)": "rain_chirps",
    "population density": "log_density",
    "time of year": "season",
}


@dataclass(frozen=True)
class Explanation:
    names: tuple[str, ...]
    values: Floats  # rows x inputs: each input's share of the predicted growth
    expected: float  # the average predicted growth
    predicted: Floats  # the forest's central growth for each row


def group_of(name: str) -> str:
    for group, start in GROUPS.items():
        if name.startswith(start):
            return group
    raise ValueError(f"No group for {name}")


def explain(data: Data, fitted_at: datetime, issues: Sequence[datetime], step: int) -> Explanation:
    """Fit the main model's forest for one step as at `fitted_at`, then explain
    its forecasts issued at `issues`, each from what was known at the time."""
    model = Forest(5, "third")
    forest, fill = model._fit(data.as_of(fitted_at), fitted_at, step)
    return explain_fitted(forest, fill, model.columns, data, issues, step)


def explain_fitted(
    forest: Any, fill: Floats, columns: list[int], data: Data, issues: Sequence[datetime], step: int
) -> Explanation:
    """SHAP values of an already fitted forest for its forecasts issued at `issues`."""
    import shap

    rows = []
    for when in issues:
        chosen = _current(data.as_of(when), when, step).inputs[:, columns]
        rows.append(np.where(np.isfinite(chosen), chosen, fill))
    # The trees compare inputs as 32-bit numbers; SHAP must see the same values.
    inputs = np.vstack(rows).astype(np.float32).astype(np.float64)
    count = len(forest.estimators_)
    trees = [
        {
            "children_left": tree.tree_.children_left,
            "children_right": tree.tree_.children_right,
            "children_default": tree.tree_.children_left,
            "features": tree.tree_.feature,
            "thresholds": tree.tree_.threshold,
            "values": tree.tree_.value[:, :, 0] / count,
            "node_sample_weight": tree.tree_.weighted_n_node_samples,
        }
        for tree in forest.estimators_
    ]
    explainer = shap.TreeExplainer({"trees": trees})
    values = np.asarray(explainer.shap_values(inputs))
    predicted = np.mean([tree.predict(inputs) for tree in forest.estimators_], axis=0)
    names = tuple(features.NAMES[i] for i in columns)
    return Explanation(names, values, float(np.ravel(explainer.expected_value)[0]), predicted)


def by_input(result: Explanation) -> list[tuple[str, float]]:
    """Mean absolute SHAP value per input, largest first."""
    mean = np.abs(result.values).mean(axis=0)
    return sorted(zip(result.names, mean.tolist(), strict=True), key=lambda x: -x[1])


def by_group(result: Explanation) -> list[tuple[str, float]]:
    """Per group: mean over rows of the absolute sum of its inputs' values.

    Inputs in a group often pull in opposite directions (rain 1 and 2 weeks
    ago), so the group's net push is summed first, then made absolute.
    """
    groups = [group_of(name) for name in result.names]
    totals = {
        group: float(np.abs(result.values[:, [g == group for g in groups]].sum(axis=1)).mean())
        for group in GROUPS
        if group in groups
    }
    return sorted(totals.items(), key=lambda x: -x[1])

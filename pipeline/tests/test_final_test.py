import argparse
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import pytest

from epinet import backtest, baselines, cli, final_test
from epinet.final_test import Run
from epinet.vintages import Data, Delay

NOW = datetime(2026, 12, 30, tzinfo=UTC)


@pytest.fixture(autouse=True)
def light_packages(monkeypatch: pytest.MonkeyPatch) -> None:
    """The checks on GitHub do not install the pretrained models."""
    monkeypatch.setattr(final_test, "PACKAGES", {"numpy": "numpy"})


def test_every_comparison_in_the_plan_is_in_the_runs() -> None:
    files = {run.file("holdout") for run in final_test.RUNS}
    assert len(files) == len(final_test.RUNS)
    models = {run.model for run in final_test.RUNS}
    assert {"persistence", "seasonal-naive", "sarima", "negative-binomial"} <= models
    assert {"forest-5-third-indices", "forest-5-third-pooled", "forest-5-third-none"} <= models
    primary = {run.model for run in final_test.RUNS if run == Run(run.model)}
    assert {"forest-5-third", "seasonal-naive", "sarima", "forest-5-third-no-climate"} <= primary


def test_every_run_is_a_valid_command(tmp_path: Path) -> None:
    for run in final_test.RUNS:
        args = cli.build_parser().parse_args(run.command("holdout", tmp_path, tmp_path))
        assert args.no_score
        assert (args.model, args.delay) == (run.model, str(run.delay))


def test_frozen_data_must_not_change(processed: Path, tmp_path: Path) -> None:
    folder = tmp_path / "run"
    folder.mkdir()
    now = datetime(2027, 1, 12, tzinfo=UTC)
    final_test.freeze(processed, folder, "rehearsal", now)
    final_test.freeze(processed, folder, "rehearsal", now)  # nothing changed: fine
    with (folder / "processed" / "weekly_cases.csv").open("a", encoding="utf-8") as handle:
        handle.write("\n")
    with pytest.raises(SystemExit, match=r"weekly_cases\.csv"):
        final_test.freeze(processed, folder, "rehearsal", now)


def test_a_missing_package_stops_the_start(
    processed: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(final_test, "PACKAGES", {"numpy": "numpy", "no_such_model": "x"})
    with pytest.raises(SystemExit, match="no_such_model"):
        final_test.freeze(processed, tmp_path / "run", "rehearsal", NOW)
    assert not (tmp_path / "run").exists()


def test_other_package_versions_stop_a_restart(
    processed: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "run"
    final_test.freeze(processed, folder, "rehearsal", NOW)
    final_test.freeze(processed, folder, "rehearsal", NOW)
    monkeypatch.setattr(final_test, "package_versions", lambda: {"numpy": "0.1"})
    with pytest.raises(SystemExit, match=r"numpy \(was .*, now 0\.1\)"):
        final_test.freeze(processed, folder, "rehearsal", NOW)


def test_the_backtest_command_cannot_score_the_hold_out(tmp_path: Path) -> None:
    words = ["--data-dir", str(tmp_path), "backtest", "--model", "persistence"]
    args = cli.build_parser().parse_args([*words, "--period", "holdout"])
    with pytest.raises(SystemExit, match="final-test"):
        args.run(args)


def test_missing_and_doubled_rows_are_found(data: Data, monkeypatch: pytest.MonkeyPatch) -> None:
    span = data.calendar.days(66)[1], data.calendar.days(69)[1]
    monkeypatch.setitem(backtest.PERIODS, "rehearsal", span)
    found = backtest.run(baselines.Persistence(), data, range(59, 72))
    found = found.subset(backtest.in_period(found, "rehearsal"))
    run = Run("persistence")
    assert final_test.forecast_problems(found, data, run, "rehearsal") == []
    keep = np.ones(len(found.step), dtype=bool)
    keep[0] = False
    problems = final_test.forecast_problems(found.subset(keep), data, run, "rehearsal")
    assert problems == [f"step {found.step[0]}: 1 of 100 rows missing"]


def test_the_newest_week_waits_for_its_revision(
    data: Data, monkeypatch: pytest.MonkeyPatch
) -> None:
    span = data.calendar.days(70)[1], data.calendar.days(93)[1]
    monkeypatch.setitem(backtest.PERIODS, "holdout", span)
    problems = final_test.data_problems(data, "holdout")
    assert f"week ending {span[1]}: outcomes for 0 of 25" in problems


def test_a_doubtful_week_is_accepted_only_in_the_rehearsal(
    data: Data, monkeypatch: pytest.MonkeyPatch
) -> None:
    span = data.calendar.days(60)[1], data.calendar.days(65)[1]
    for period in final_test.PERIODS:
        monkeypatch.setitem(backtest.PERIODS, period, span)
    truth = {key: t for key, t in data.truth.items() if key[0] != 62}
    doubtful = replace(data, truth=truth)
    end = f"week ending {data.calendar.days(62)[1]}: outcomes for 0 of 25"
    assert end not in final_test.data_problems(doubtful, "rehearsal")
    assert end in final_test.data_problems(doubtful, "holdout")

    cases = tuple(c for c in data.cases if c.week != 62)
    missing = replace(doubtful, cases=cases)
    assert end in final_test.data_problems(missing, "rehearsal")


def test_horizon_counts_from_the_issue_week(data: Data) -> None:
    found = final_test.by_horizon(backtest.run(baselines.Persistence(), data, [66]))
    assert sorted(set(found.step.tolist())) == [1, 2, 3, 4, 5]
    assert (found.target_week == found.origin + found.step).all()


def test_opening_twice_needs_a_reason(processed: Path, tmp_path: Path) -> None:
    final_test.record_opening(tmp_path, "")
    with pytest.raises(SystemExit, match="already opened"):
        final_test.record_opening(tmp_path, "")
    final_test.record_opening(tmp_path, "the printer broke")


def test_the_hold_out_path_scores_made_up_weeks(
    processed: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The real path, on invented 2026 numbers: no crash is left for the day itself."""
    monkeypatch.setitem(
        backtest.PERIODS, "holdout", (date(2025, 12, 29), date.fromisocalendar(2026, 23, 7))
    )
    folder = tmp_path / "run"
    folder.mkdir()
    final_test.freeze(processed, folder, "holdout", datetime(2027, 1, 12, tzinfo=UTC))
    # Every model is played by a baseline: this tests the plumbing, not the models.
    made: dict[tuple[Delay, tuple[int, ...]], str] = {}
    for run in final_test.RUNS:
        path = folder / "backtest" / run.file("holdout")
        key = run.delay, run.steps
        if key not in made:
            stand_in = Run("persistence", run.delay, run.steps)
            words = stand_in.command("holdout", folder, tmp_path)
            args = cli.build_parser().parse_args(words)
            assert args.run(args) == 0
            made[key] = (folder / "backtest" / stand_in.file("holdout")).read_text("utf-8")
        path.write_text(made[key], encoding="utf-8")
    assert "WIS" not in capsys.readouterr().out  # nothing is scored before the opening
    assert cli._final_score("holdout", folder) == 0
    text = next(folder.glob("results-*.txt")).read_text(encoding="utf-8")
    assert "Primary (H1)" in text
    assert "not run" not in text.split("Tests, one missing")[0]


def test_score_refuses_an_unready_hold_out(processed: Path, tmp_path: Path) -> None:
    folder = tmp_path / "final-test" / "holdout"
    folder.mkdir(parents=True)
    final_test.freeze(processed, folder, "holdout", datetime(2027, 1, 12, tzinfo=UTC))
    args = argparse.Namespace(
        data_dir=tmp_path, period="holdout", stage="score", open_holdout=final_test.PHRASE, again=""
    )
    with pytest.raises(SystemExit, match="Not scored"):
        cli._final_test(args)
    assert not (folder / "opened.json").exists()

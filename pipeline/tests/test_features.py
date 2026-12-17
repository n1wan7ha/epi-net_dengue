import csv
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from epinet import features, vintages
from epinet.units import WEEKLY_UNITS
from epinet.vintages import DISTRICTS, Climate, Data, Delay

COLOMBO, AMPARA = DISTRICTS.index("Colombo"), DISTRICTS.index("Ampara")
LAST_FRIDAY = date(2025, 12, 26)
BULLETINS = 24  # weeks 1 to 24 of 2026, so the last ones are after 31 May


def cases_for(unit: str, week: int) -> int:
    return 20 + WEEKLY_UNITS.index(unit) + week % 7


def write(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


@pytest.fixture(scope="module")
def processed(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Seventy history weeks, then bulletins that revise each week upwards by one."""
    folder = tmp_path_factory.mktemp("processed")
    history: list[dict[str, object]] = []
    for week in range(70):
        end = LAST_FRIDAY - timedelta(weeks=69 - week)
        for unit in WEEKLY_UNITS:
            doubt = "zero, nearby weeks about 20" if (week, unit) == (60, "Colombo") else ""
            history.append(
                {
                    "week_start": end - timedelta(days=6),
                    "week_end": end,
                    "unit": unit,
                    "cases": 0 if doubt else cases_for(unit, week),
                    "doubt": doubt,
                }
            )
    write(folder / "history_weekly.csv", history)

    bulletins: list[dict[str, object]] = []
    for number in range(1, BULLETINS + 1):
        report = date.fromisocalendar(2026, number, 7)
        real = datetime(report.year, report.month, report.day, 18, 30, tzinfo=UTC)
        uploaded = real + timedelta(days=5) if number >= 22 else datetime(2026, 6, 3, tzinfo=UTC)
        for back, revised in ((0, 0), (1, 1)):
            for unit in WEEKLY_UNITS:
                bulletins.append(
                    {
                        "report_week_end": report,
                        "week_end": report - timedelta(weeks=back),
                        "measure": "weekly",
                        "unit": unit,
                        "cases": cases_for(unit, 69 + number - back) + revised,
                        "starred": False,
                        "check": "mismatch" if (number, back) == (10, 1) else "ok",
                        "available_at": uploaded.isoformat(),
                        "sha256": f"file{number}",
                    }
                )
    write(folder / "weekly_cases.csv", bulletins)

    first = LAST_FRIDAY - timedelta(weeks=100)
    write(
        folder / "climate_daily.csv",
        [
            {
                "date": first + timedelta(days=day),
                "district": name,
                "rain_chirps_mm": 2,
                "rain_era5_mm": 1,
                "temp_mean_c": 27,
                "humidity_pct": 80,
            }
            for day in range(7 * 128)
            for name in DISTRICTS
        ],
    )
    write(
        folder / "climate_indices.csv",
        [
            {"index": name, "month": date(year, month, 1), "value": year + month / 100}
            for name in ("nino34", "dipole")
            for year in (2024, 2025, 2026)
            for month in range(1, 13)
        ],
    )
    return folder


@pytest.fixture(scope="module")
def data(processed: Path) -> Data:
    return vintages.load(processed, Delay.TWO_MISSING)


def test_issue_day_is_tuesday_in_both_calendars(data: Data) -> None:
    friday, sunday = data.calendar.index(LAST_FRIDAY), data.calendar.index(date(2026, 1, 4))
    assert sunday == friday + 1
    assert data.calendar.issue_time(friday) == datetime(2025, 12, 30, 6, 30, tzinfo=UTC)
    assert data.calendar.issue_time(sunday) == datetime(2026, 1, 6, 6, 30, tzinfo=UTC)
    after_the_data = data.calendar.issue_time(len(data.calendar) + 2)
    assert after_the_data == data.calendar.issue_time(len(data.calendar) - 1) + timedelta(weeks=3)


@pytest.mark.parametrize(("delay", "missing"), [(Delay.TWO_MISSING, 2), (Delay.ONE_MISSING, 1)])
def test_assumed_delay_hides_the_newest_weeks(processed: Path, delay: Delay, missing: int) -> None:
    data = vintages.load(processed, delay)
    for origin in (40, 69, 70, 80, 93):
        known = data.known_at(data.calendar.issue_time(origin))
        assert known.newest_week == origin - missing


def test_real_upload_times_are_used_from_31_may(processed: Path) -> None:
    data = vintages.load(processed, Delay.REAL)
    week_23 = data.calendar.index(date(2026, 6, 7))
    uploaded = datetime(2026, 6, 12, 18, 30, tzinfo=UTC)
    assert data.known_at(uploaded - timedelta(seconds=1)).newest_week == week_23 - 1
    assert data.known_at(uploaded).newest_week == week_23


def test_a_revision_is_not_seen_before_its_bulletin(data: Data) -> None:
    week = data.calendar.index(date(2026, 2, 1))
    original = cases_for("Colombo", week)
    seen = [
        data.known_at(data.calendar.issue_time(week + later)).cases[week, COLOMBO]
        for later in (2, 3)
    ]
    assert seen == [original, original + 1]


def test_truth_is_the_first_revision_unless_it_failed_its_check(data: Data) -> None:
    week_5, week_9, last = (
        data.calendar.index(date.fromisocalendar(2026, n, 7)) for n in (5, 9, BULLETINS)
    )
    assert data.truth[week_5, "Colombo"].cases == cases_for("Colombo", week_5) + 1
    assert data.truth[week_9, "Colombo"].cases == cases_for("Colombo", week_9)
    assert (last, "Colombo") not in data.truth  # not revised yet


def test_doubtful_values_are_not_truth_but_features_still_see_them(data: Data) -> None:
    assert (60, "Colombo") not in data.truth
    assert (60, "Kandy") in data.truth
    assert data.known_at(data.calendar.issue_time(62)).cases[60, COLOMBO] == 0


def test_ampara_includes_kalmunai(data: Data) -> None:
    expected = cases_for("Ampara", 50) + cases_for("Kalmunai", 50)
    assert data.truth[50, "Ampara"].cases == expected
    assert data.known_at(data.calendar.issue_time(60)).cases[50, AMPARA] == expected


def test_climate_appears_only_after_its_delay(data: Data) -> None:
    climate = data.climate.known_at(datetime(2026, 1, 6, 6, 30, tzinfo=UTC)).values[:, COLOMBO]

    def last_day(variable: int) -> date:
        known = np.flatnonzero(np.isfinite(climate[:, variable]))
        return data.climate.first_day + timedelta(days=int(known[-1]))

    assert last_day(0) == date(2025, 12, 27)  # ERA5-Land: 10 days
    assert last_day(3) == date(2025, 10, 31)  # CHIRPS: 60 days after the month ends


def test_feature_values(data: Data) -> None:
    origin = 66
    snap = features.snapshot(data.known_at(data.calendar.issue_time(origin)))
    named = dict(zip(features.NAMES, snap.inputs[COLOMBO], strict=False))
    per_100k = 100_000 / features.POPULATION[COLOMBO]
    # Week 60 is a doubtful zero, but nobody could know that yet.
    assert named["log_rate_lag0"] == pytest.approx(np.log1p(cases_for("Colombo", 64) * per_100k))
    assert named["log_rate_lag4"] == 0
    assert named["rain_era5_block0"] == 7
    assert named["rain_chirps_old"] == 2 * 28
    assert named["temperature_block11"] == 27
    assert np.isfinite(snap.inputs).all()


def test_growth_target_converts_back_to_the_rate(data: Data) -> None:
    built = features.snapshots(data, range(60, 66))
    rows = features.rows_for_step(data, built, 6)
    assert rows.inputs.shape == (6 * 25, len(features.NAMES))
    assert rows.target_week[0] == built[0].newest_week + 6
    ok = np.isfinite(rows.target)
    assert np.expm1(rows.target + rows.base)[ok] == pytest.approx(rows.true_rate[ok])


def test_training_rows_need_a_published_outcome(data: Data) -> None:
    built = features.snapshots(data, range(54, 80))
    now = data.calendar.issue_time(80)
    train = features.rows_for_step(data, built, 6).trainable(now)
    assert (train.target_known <= np.datetime64(now.replace(tzinfo=None))).all()
    # Week 78 is visible, but its true value is the revision printed a week later.
    assert train.target_week.max() == 77


@pytest.mark.parametrize("delay", list(Delay))
def test_no_feature_depends_on_the_future(processed: Path, delay: Delay) -> None:
    data = vintages.load(processed, delay)
    for origin in range(54, len(data.calendar), 5):
        assert features.leaks(data, origin) == []


def test_the_leak_test_catches_unfiltered_cases(
    data: Data, monkeypatch: pytest.MonkeyPatch
) -> None:
    honest = Data.known_at
    monkeypatch.setattr(Data, "known_at", lambda self, when: honest(self, when + timedelta(days=7)))
    found = features.leaks(data, 80)
    assert "log_rate_lag0" in found
    assert "base" in found


def test_the_leak_test_catches_unfiltered_climate(
    data: Data, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Climate, "known_at", lambda self, when: self)
    monkeypatch.setattr(features, "NEWEST_CLIMATE_DAYS", 9)
    found = features.leaks(data, 80)
    assert "rain_era5_block0" in found
    assert "log_rate_lag0" not in found


def test_a_wrong_climate_window_gives_missing_values_not_the_future(
    data: Data, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(features, "NEWEST_CLIMATE_DAYS", 9)
    snap = features.snapshot(data.known_at(data.calendar.issue_time(80)))
    assert np.isnan(snap.inputs[:, features.NAMES.index("rain_era5_block0")]).all()


def test_every_chirps_day_used_is_published_whatever_the_date(data: Data) -> None:
    climate = replace(data.climate, first_day=date(2023, 1, 1))
    for week in range(60, 115):
        when = datetime(2023, 1, 3, 6, 30, tzinfo=UTC) + timedelta(weeks=week)
        day = climate.day(when.date() - timedelta(days=features.CHIRPS_DAYS[0]))
        assert climate.available(when)[: day + 1, 3].all()


def test_ocean_indices_wait_for_their_delay_and_stay_optional(data: Data) -> None:
    origin = data.calendar.index(LAST_FRIDAY)  # issued on 30 December 2025
    snap = features.snapshot(data.known_at(data.calendar.issue_time(origin)))
    assert snap.indices.tolist() == [2025.11, 2025.08, 2025.07]
    plain = features.rows_for_step(data, [snap], 6)
    extended = features.rows_for_step(data, [snap], 6, with_indices=True)
    assert plain.inputs.shape[1] == len(features.NAMES)
    assert extended.inputs[:, len(features.NAMES) :].tolist() == [snap.indices.tolist()] * 25


def test_the_leak_test_covers_ocean_indices(data: Data, monkeypatch: pytest.MonkeyPatch) -> None:
    honest = Data.known_at
    monkeypatch.setattr(
        Data,
        "known_at",
        lambda self, when: replace(honest(self, when), indices=self.indices),
    )
    assert features.leaks(data, 80) == ["ocean indices"]

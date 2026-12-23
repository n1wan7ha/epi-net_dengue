"""Made-up data shared by the feature and backtest tests."""

import csv
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from epinet import vintages
from epinet.units import WEEKLY_UNITS
from epinet.vintages import DISTRICTS, Data, Delay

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

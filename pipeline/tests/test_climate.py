from datetime import date, timedelta
from pathlib import Path

import pytest

from epinet.ingest import climate
from epinet.ingest.climate import CHIRPS, ERA5_LAND, Product, Rows
from epinet.units import DISTRICTS

VALUES = {
    "precipitation": 5.0,
    "temperature_2m": 300.15,
    "temperature_2m_min": 297.15,
    "temperature_2m_max": 304.15,
    "dewpoint_temperature_2m": 296.15,
    "total_precipitation_sum": 0.004,
}


class FakeEarthEngine:
    """CHIRPS stops earlier than ERA5-Land, as in real life."""

    def __init__(self) -> None:
        self.last = {"chirps": date(2006, 7, 31), "era5_land": date(2006, 8, 20)}
        self.calls = 0

    def __call__(self, product: Product, start: date, end: date) -> Rows:
        self.calls += 1
        days = min((end - start).days, (self.last[product.key] - start).days + 1)
        return [
            {
                "date": (start + timedelta(days=i)).isoformat(),
                "name": name,
                **{band: VALUES[band] for band in product.bands},
            }
            for i in range(days)
            for name in DISTRICTS
        ]


def test_finished_pieces_are_kept_and_the_newest_is_refreshed(tmp_path: Path) -> None:
    source, today = FakeEarthEngine(), date(2006, 9, 1)
    assert climate.download(source, tmp_path, today) == source.last
    assert source.calls == 4
    source.last["chirps"] = date(2006, 8, 31)
    assert climate.download(source, tmp_path, today) == source.last
    assert source.calls == 6


def test_table_converts_units_and_leaves_late_rain_empty(tmp_path: Path) -> None:
    climate.download(FakeEarthEngine(), tmp_path, date(2006, 9, 1))
    rows = {(row[0], row[1]): row[2:] for row in climate.table(tmp_path)}
    rain, era5_rain, mean, low, high, dew, humidity = rows["2006-07-31", "Galle"]
    assert (rain, era5_rain, mean, low, high, dew) == (5.0, 4.0, 27.0, 24.0, 31.0, 23.0)
    assert humidity == pytest.approx(78.8, abs=0.3)
    assert rows["2006-08-01", "Galle"][0] == ""


def test_dry_days_count_as_numbers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(VALUES, "precipitation", 0)
    climate.download(FakeEarthEngine(), tmp_path, date(2006, 9, 1))
    first = next(iter(climate.table(tmp_path)))
    assert isinstance(first[2], float)


def test_gaps_are_rejected() -> None:
    start, end = date(2006, 1, 1), date(2006, 6, 30)
    rows = FakeEarthEngine()(CHIRPS, start, end)
    assert climate.check(CHIRPS, rows, start, end) == date(2006, 6, 29)
    with pytest.raises(climate.ClimateError, match="days are missing"):
        climate.check(CHIRPS, [r for r in rows if r["date"] != "2006-02-01"], start, end)
    with pytest.raises(climate.ClimateError, match="districts are missing"):
        climate.check(CHIRPS, rows[1:], start, end)
    with pytest.raises(climate.ClimateError, match="no "):
        climate.check(ERA5_LAND, rows, start, end)


def test_rain_agreement_uses_whole_weeks_only() -> None:
    monday = date(2026, 1, 5)
    rows = [
        ((monday + timedelta(days=i)).isoformat(), "Galle", float(i), 2.0 * i) for i in range(21)
    ]
    part = [((monday + timedelta(days=21)).isoformat(), "Galle", 500.0, 0.0)]
    assert climate.rain_agreement(rows + part)["Galle"] == pytest.approx(1)


def test_humidity_is_never_above_100() -> None:
    assert climate.relative_humidity(25.0, 25.1) == 100

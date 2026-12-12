"""Small made-up reports in the official layout."""

from datetime import date

import pytest

from epinet.readers import Check, ReadError
from epinet.readers.daily import read_daily
from epinet.readers.weekly import WeeklyReport, read_weekly
from epinet.units import DAILY_UNITS, DISTRICTS, WEEKLY_UNITS, district_of, weekly_unit_of

ROW = ["1", "2", "3*", "4", "1,050", "2,000"]


def weekly_text(
    rows: dict[str, list[str]] | None = None,
    total: str | None = "Total* 26 52 78* 104 27,300 52,000",
    stated: str = "104",
) -> str:
    table = {unit: ROW for unit in WEEKLY_UNITS} | (rows or {})
    lines = [
        "Week 48 (23rd - 29th November 2026)",
        f"During the 48th week, {stated} suspected dengue cases were",
        *(f"reported in {unit} {' '.join(values)}" for unit, values in table.items()),
    ]
    return "\n".join([*lines, total] if total else lines)


def pick(report: WeeklyReport, unit: str) -> list[int]:
    return [value.cases for value in report.values if value.unit == unit]


def test_weekly_values_dates_and_revision_marks() -> None:
    report = read_weekly(weekly_text())
    galle = [value for value in report.values if value.unit == "Galle"]
    assert [(v.measure, v.week_end, v.cases, v.starred) for v in galle] == [
        ("weekly", date(2025, 11, 23), 1, False),
        ("weekly", date(2025, 11, 30), 2, False),
        ("weekly", date(2026, 11, 22), 3, True),
        ("weekly", date(2026, 11, 29), 4, False),
        ("cumulative", date(2025, 11, 30), 1050, False),
        ("cumulative", date(2026, 11, 29), 2000, False),
    ]
    assert all(value.check == Check.OK for value in report.values)
    assert report.notes == ()


def test_weekly_nil_is_zero_even_when_cut_off() -> None:
    rows = {"Mannar": ["Nil", "Ni", "-", "4", "1,050", "2,000"]}
    report = read_weekly(weekly_text(rows, "Total* 25 50 75* 104 27,300 52,000"))
    assert pick(report, "Mannar") == [0, 0, 0, 4, 1050, 2000]
    assert report.notes == ()


def test_weekly_wrong_digit_fails_only_its_own_column() -> None:
    rows = {"Kandy": ["1", "2", "3", "9", "1,050", "2,000"]}
    report = read_weekly(weekly_text(rows))
    checks = [value.check for value in report.values if value.unit == "Kandy"]
    assert checks == [Check.OK, Check.OK, Check.OK, Check.MISMATCH, Check.OK, Check.OK]
    assert "rows add to 109, total says 104" in report.notes[0]


def test_weekly_uses_the_sentence_when_the_total_row_is_broken() -> None:
    report = read_weekly(weekly_text(total="Total* 26 52 78* 27,300 52,000"))
    checks = [value.check for value in report.values if value.unit == "Kandy"]
    assert checks[3] == Check.OK
    assert checks.count(Check.UNCHECKED) == 5


def test_weekly_missing_row_is_an_error() -> None:
    with pytest.raises(ReadError, match="Jaffna"):
        read_weekly(weekly_text().replace("in Jaffna", "in Jafna"))


def daily_text(total: int = 2800, date_text: str = "11.12.2026") -> str:
    spelled = [unit.replace("Nuwara Eliya", "Nuwaraeliya") for unit in DAILY_UNITS]
    lines = ["Current Status of Dengue in Sri Lanka", f"As of {date_text} midnight"]
    lines += [f"2026 {total} District/Unit No of Cases %"]
    lines += [f"May 8590 {unit} 100 3.57% Western 900 32.1%" for unit in spelled]
    return "\n".join(lines)


def test_daily_reads_every_unit() -> None:
    report = read_daily(daily_text())
    assert report.as_of == date(2026, 12, 11)
    assert report.cumulative == dict.fromkeys(DAILY_UNITS, 100)
    assert report.check == Check.OK


def test_daily_wrong_total_is_flagged_not_fixed() -> None:
    report = read_daily(daily_text(total=3000))
    assert report.check == Check.MISMATCH
    assert sum(report.cumulative.values()) == 2800


def test_daily_unreadable_layout_is_an_error() -> None:
    with pytest.raises(ReadError, match="NIHS"):
        read_daily(daily_text().replace("NIHS", "N I H S"))


def test_unit_mapping() -> None:
    assert len(DISTRICTS) == 25
    assert {district_of(unit) for unit in DAILY_UNITS} == set(DISTRICTS)
    assert {weekly_unit_of(unit) for unit in DAILY_UNITS} == set(WEEKLY_UNITS)

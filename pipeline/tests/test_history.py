from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest

from epinet.ingest import history
from epinet.ingest.history import Week
from epinet.units import WEEKLY_UNITS

HEADER = "year,week,start.date,end.date,district,cases\n"


def weeks(*totals: int) -> list[Week]:
    start = date(2020, 1, 4)
    return [
        Week(
            start + timedelta(weeks=i),
            start + timedelta(weeks=i, days=6),
            {unit: total if unit == "Colombo" else 0 for unit in WEEKLY_UNITS},
        )
        for i, total in enumerate(totals)
    ]


def test_parse_reads_both_date_styles_and_fixes_spelling() -> None:
    text = (
        HEADER
        + "2006,52,12/23/2006,12/29/2006,NuwaraEliya,4\n"
        + "2006,52,12/23/2006,12/29/2006,Hambanthota,5\n"
        + "2026,37,2026-09-07,2026-09-13,Kalmune,0\n"
    )
    first, last = history.parse(text)
    assert first == Week(
        date(2006, 12, 23), date(2006, 12, 29), {"Nuwara Eliya": 4, "Hambantota": 5}
    )
    assert last.cases == {"Kalmunai": 0}


def test_parse_rejects_a_repeated_row() -> None:
    row = "2006,52,12/23/2006,12/29/2006,Galle,4\n"
    with pytest.raises(history.HistoryError):
        history.parse(HEADER + row + row)


def test_normal_weeks_have_no_issues() -> None:
    assert history.find_issues(weeks(200, 210, 190, 205, 220)) == []


def test_odd_weeks_are_listed() -> None:
    data = weeks(200, 210, 20, 205, 205)
    del data[0].cases["Galle"]
    problems = [problem for _, problem in history.find_issues(data)]
    assert problems == [
        "missing Galle",
        "total 20, nearby weeks about 205",
        "every value is the same as the week before",
    ]


def test_lag_comparison_finds_a_one_week_shift() -> None:
    data = weeks(10, 50, 20, 90, 30, 70)
    # Bulletin weeks end on Sunday, two days after the history's Friday.
    bulletins = {data[i].end + timedelta(days=2): data[i + 1].cases for i in range(len(data) - 1)}
    best = min(history.compare_lags(data, bulletins), key=lambda r: r.difference)
    assert (best.lag_weeks, best.exact, best.difference) == (1, 5 * 26, 0)


def test_changed_file_is_rejected(tmp_path: Path) -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(200, text=HEADER))
    with httpx.Client(transport=transport) as client, pytest.raises(history.HistoryError):
        history.download(client, tmp_path)
    assert not list(tmp_path.iterdir())

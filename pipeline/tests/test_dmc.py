from datetime import UTC, datetime, timedelta

import pytest

from epinet.ingest import dmc


def row(title: str, day: str, hour: str, file: str) -> str:
    return (
        f"<tr><td>{title}</td><td>{day}</td><td>{hour}</td>"
        f'<td><a href="/images/dmcreports/{file}">Download</a></td></tr>'
    )


PAGE = (
    "<table><tr><th>Title</th><th>Date</th><th>Time (24h)</th><th></th></tr>"
    + row("Weather Forecast", "2026-12-26", "05:30", "Weather_Report_at_0530__1.pdf")
    + row("Weather Forecast", "2026-12-26", "12:30", "Advisory_for_Thunderstorms_1230hrs__2.pdf")
    + row("Heavy Rain", "2026-12-25", "12:30", "Heavy_Rain_at_1230hrs__3.pdf")
    + row(
        "Advisory for the Low Pressure Area (Tamil Language)",
        "2026-12-04",
        "16:00",
        "LP_Tamil__4.pdf",
    )
    + row("Fishermen Bulletin for Strong Winds", "2026-12-25", "11:00", "Fish__5.pdf")
    + row("Advisory for Strong Winds &amp; Rough Seas", "2026-12-25", "11:00", "Wind__6.pdf")
    + "</table>"
)


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Advisory for heavy rain", "heavy_rain"),
        ("Advisory-Heavy rain - amended", "heavy_rain"),
        ("Advisory for Thunderstorm", "thunderstorm"),
        ("Advisory for Lightning", "thunderstorm"),
        ("Warning for the Cyclonic Storm in the Southwest Bay of Bengal (Red)", "cyclone"),
        ("Advisory for the low-pressure area (Tamil)", "cyclone"),
        ("Special Weather Bulletin", "special"),
        ("Weather Forecast", None),
        ("Weather Report at 0600hrs", None),
        ("Weather forecast for multi-day boats", None),
        ("The Withdrawal Of Flood Warning in Gin River Basin", None),
        ("Water level & Rainfall", None),
    ],
)
def test_kind(title: str, expected: str | None) -> None:
    assert dmc.kind(title) == expected


def test_parse_keeps_advisories_and_reads_mislabelled_files() -> None:
    items = dmc.parse(PAGE)
    assert [(i.kind, i.title) for i in items] == [
        ("thunderstorm", "Advisory for Thunderstorms 1230hrs"),
        ("heavy_rain", "Heavy Rain"),
        ("cyclone", "Advisory for the Low Pressure Area (Tamil Language)"),
        ("wind", "Advisory for Strong Winds & Rough Seas"),
    ]
    assert items[0].issued == "2026-12-26T12:30:00+05:30"
    assert (
        items[0].url
        == "https://www.dmc.gov.lk/images/dmcreports/Advisory_for_Thunderstorms_1230hrs__2.pdf"
    )
    assert items[2].tamil and not items[0].tamil


def test_parse_fails_loudly_when_layout_changes() -> None:
    with pytest.raises(dmc.DmcError):
        dmc.parse("<html>maintenance</html>")


def test_recent_keeps_three_days_newest_first_once() -> None:
    items = dmc.parse(PAGE)
    now = datetime(2026, 12, 26, 9, 0, tzinfo=UTC)
    kept = dmc.recent(items + items, now)
    assert [i.issued[:10] for i in kept] == ["2026-12-26", "2026-12-25", "2026-12-25"]


def test_needs_writing_only_on_change_or_after_refresh() -> None:
    now = datetime(2026, 12, 26, 9, 0, tzinfo=UTC)
    items = dmc.parse(PAGE)[:1]
    first = dmc.content(items, now)
    refresh = timedelta(hours=6)
    assert dmc.needs_writing(None, first, refresh)
    assert not dmc.needs_writing(first, dmc.content(items, now + timedelta(hours=1)), refresh)
    assert dmc.needs_writing(first, dmc.content(items, now + timedelta(hours=6)), refresh)
    assert dmc.needs_writing(first, dmc.content([], now + timedelta(minutes=30)), refresh)
    assert first["checked"] == "2026-12-26T14:30+05:30"

from datetime import date

import pytest

from epinet.build_cases import CaseTables, compare, distinct_documents
from epinet.ingest.ndcu import ManifestRow
from epinet.readers import Check

SUNDAY, NEXT_SUNDAY = date(2026, 11, 22), date(2026, 11, 29)


def test_comparison_uses_first_versions_and_joins_city_units() -> None:
    tables = CaseTables(
        daily=[
            (SUNDAY, "Colombo", 100, Check.OK, "2026-11-23T03:00:00Z", "a"),
            (SUNDAY, "CMC", 50, Check.OK, "2026-11-23T03:00:00Z", "a"),
            (NEXT_SUNDAY, "Colombo", 130, Check.OK, "2026-11-30T03:00:00Z", "b"),
            (NEXT_SUNDAY, "CMC", 60, Check.OK, "2026-11-30T03:00:00Z", "b"),
            (NEXT_SUNDAY, "Colombo", 999, Check.OK, "2026-12-01T03:00:00Z", "corrected"),
        ],
        weekly=[
            (NEXT_SUNDAY, NEXT_SUNDAY, "weekly", "Colombo", 40, False, Check.OK,
             "2026-12-04T03:00:00Z", "c"),
            (NEXT_SUNDAY, NEXT_SUNDAY, "weekly", "Colombo", 77, False, Check.OK,
             "2026-12-09T03:00:00Z", "corrected"),
        ],
    )  # fmt: skip
    result = compare(tables)
    assert (result.weeks, result.pairs, result.exact) == (1, 1, 1)
    assert (result.daily_total, result.bulletin_total) == (40, 40)
    assert result.median_days_earlier == pytest.approx(4.0)


def test_same_file_uploaded_twice_keeps_the_earliest_time() -> None:
    def row(uploaded: str, sha: str) -> ManifestRow:
        return ManifestRow("daily", "2026-12-11", uploaded, uploaded, uploaded, sha, 1, "u.pdf")

    late, early, other = row("2026-12-13", "x"), row("2026-12-12", "x"), row("2026-12-14", "y")
    assert distinct_documents([late, early, other], "daily") == [early, other]

import csv
from datetime import date
from pathlib import Path

import pytest

from epinet import hand_check
from epinet.build_cases import WEEKLY_HEADER, write_csv
from epinet.ingest.ndcu import ManifestRow, archive_path, write_manifest
from epinet.readers.weekly import table_columns
from epinet.units import WEEKLY_UNITS


def test_column_headings_follow_the_bulletin() -> None:
    week_31 = date.fromisocalendar(2026, 31, 7)
    assert [hand_check.column_heading(week_31, c) for c in range(1, 7)] == [
        "2025, week 30", "2025, week 31", "2026, week 30", "2026, week 31",
        "Up to week 31, 2025", "Up to week 31, 2026",
    ]  # fmt: skip
    # Week 1 prints "2024/2025" and "2025/2026" above its week columns.
    week_1 = date(2026, 1, 4)
    assert hand_check.column_heading(week_1, 1) == "2024/2025, week 52"
    assert hand_check.column_heading(week_1, 4) == "2025/2026, week 01"
    assert hand_check.column_heading(week_1, 6) == "Up to week 01, 2026"


@pytest.mark.parametrize(
    ("typed", "expected"),
    [("1,234", (1234, False)), (" 12* ", (12, True)), ("Nil", (0, False)), ("-", (0, False)),
     ("", None)],
)  # fmt: skip
def test_parse_entry(typed: str, expected: tuple[int, bool] | None) -> None:
    assert hand_check.parse_entry(typed) == expected


def test_error_upper_limit() -> None:
    assert hand_check.error_upper_limit(0, 600) == pytest.approx(1 - 0.05 ** (1 / 600))
    assert hand_check.error_upper_limit(0, 600) < 0.005
    assert hand_check.error_upper_limit(0, 300) > 0.005
    assert hand_check.error_upper_limit(1, 100) == pytest.approx(0.0466, abs=1e-4)
    assert hand_check.error_upper_limit(0, 0) == 1.0


def _archive(tmp_path: Path, weeks: int) -> tuple[Path, Path, Path]:
    """A fake archive with one bulletin per week, every cell holding row * 10 + column."""
    raw, manifest, weekly = tmp_path / "raw", tmp_path / "ndcu.csv", tmp_path / "weekly.csv"
    rows, values = [], []
    for week in range(1, weeks + 1):
        end = date.fromisocalendar(2026, week, 7)
        sha = f"{week:064x}"
        row = ManifestRow("weekly", end.isoformat(), "2026-06-03T00:00:00Z", "", "", sha, 1,
                          f"https://example.org/Weekly-Week-{week:02d}.pdf")  # fmt: skip
        archive_path(raw, row).parent.mkdir(parents=True, exist_ok=True)
        archive_path(raw, row).write_bytes(b"%PDF")
        rows.append(row)
        for r, unit in enumerate(WEEKLY_UNITS, 1):
            for c, (measure, column_end) in enumerate(table_columns(end), 1):
                values.append((end, column_end, measure, unit, r * 10 + c, c == 3, "ok",
                               row.uploaded_at, sha))  # fmt: skip
    write_manifest(manifest, rows)
    write_csv(weekly, WEEKLY_HEADER, values)
    return raw, manifest, weekly


def test_make_and_score(tmp_path: Path) -> None:
    raw, manifest, weekly = _archive(tmp_path, weeks=6)
    out = tmp_path / "check"
    assert hand_check.make(weekly, manifest, raw, out, reports=4, per_report=5) == 20
    assert len(list(out.glob("week-*.pdf"))) == 4

    with (out / "sheet.csv").open(encoding="utf-8-sig") as handle:
        cells = list(csv.DictReader(handle))
    assert all(cell["you_read"] == "" for cell in cells)  # the sheet never shows the answer
    # Type what the fake bulletin holds, with one mistake and one cell left blank.
    for cell in cells:
        row = WEEKLY_UNITS.index(cell["row"]) + 1
        column = int(cell["column"])
        cell["you_read"] = f"{row * 10 + column}{'*' if column == 3 else ''}"
    cells[0]["you_read"] = "999"
    cells[1]["you_read"] = ""
    with (out / "sheet.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, hand_check.SHEET_HEADER)
        writer.writeheader()
        writer.writerows(cells)

    result = hand_check.score(out / "sheet.csv", weekly)
    assert (result.checked, result.agree, result.blank) == (19, 18, 1)
    assert [d.id for d in result.disagreements] == [cells[0]["id"]]


def test_same_seed_same_sample(tmp_path: Path) -> None:
    raw, manifest, weekly = _archive(tmp_path, weeks=6)
    hand_check.make(weekly, manifest, raw, tmp_path / "a", reports=3, per_report=4)
    hand_check.make(weekly, manifest, raw, tmp_path / "b", reports=3, per_report=4)
    assert (tmp_path / "a" / "sheet.csv").read_bytes() == (
        tmp_path / "b" / "sheet.csv"
    ).read_bytes()

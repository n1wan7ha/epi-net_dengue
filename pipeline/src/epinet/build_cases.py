"""Build the case tables from the archive, and compare the two sources."""

from __future__ import annotations

import csv
import statistics
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

import pdfplumber

from epinet.ingest.ndcu import ManifestRow, archive_path, file_name, read_manifest
from epinet.readers import Check, ReadError
from epinet.readers.daily import read_daily
from epinet.readers.weekly import read_weekly
from epinet.units import weekly_unit_of

WEEKLY_HEADER = (
    "report_week_end", "week_end", "measure", "unit", "cases", "starred", "check",
    "available_at", "sha256",
)  # fmt: skip
DAILY_HEADER = ("as_of", "unit", "cumulative_cases", "check", "available_at", "sha256")
ISSUE_HEADER = ("kind", "file", "problem", "sha256")


@dataclass
class CaseTables:
    weekly: list[tuple[object, ...]] = field(default_factory=list)
    daily: list[tuple[object, ...]] = field(default_factory=list)
    issues: list[tuple[str, str, str, str]] = field(default_factory=list)
    documents: int = 0


def distinct_documents(rows: Iterable[ManifestRow], kind: str) -> list[ManifestRow]:
    """Keep each distinct file once, with the earliest upload time we can prove."""
    first: dict[str, ManifestRow] = {}
    for row in rows:
        if row.kind == kind and (
            row.sha256 not in first or row.uploaded_at < first[row.sha256].uploaded_at
        ):
            first[row.sha256] = row
    return sorted(first.values(), key=lambda row: (row.period_end, row.uploaded_at))


def page_text(path: Path) -> str:
    with pdfplumber.open(path) as pdf:
        page = pdf.pages[0]
        for char in page.chars:
            # Some files turn the text by an invisible amount, and pdfplumber then
            # reads it as vertical. Text that is really turned is left alone.
            across, up, sideways, _, _, _ = char["matrix"]
            if abs(up) + abs(sideways) < 0.01 * abs(across):
                char["upright"] = True
        return page.extract_text() or ""


def picture_text(path: Path) -> str:
    """Read the page as a picture. Needs the ocr extra and Tesseract."""
    from epinet.readers import ocr

    return ocr.page_text(ocr.render(path))


def build(raw_dir: Path, manifest_path: Path) -> CaseTables:
    tables = CaseTables()
    manifest = read_manifest(manifest_path)
    for kind in ("weekly", "daily"):
        for row in distinct_documents(manifest, kind):
            tables.documents += 1
            add = _add_weekly if kind == "weekly" else _add_daily
            path = archive_path(raw_dir, row)
            try:
                notes = add(tables, row, page_text(path))
            except ReadError as error:
                notes = [f"text not read: {error}"]
                try:
                    notes += [*add(tables, row, picture_text(path)), "read by OCR, please check"]
                except (ReadError, ImportError, RuntimeError) as failure:
                    notes.append(f"OCR failed: {failure}")
            tables.issues += [(kind, file_name(row.url), note, row.sha256) for note in notes]
    return tables


def _add_weekly(tables: CaseTables, row: ManifestRow, text: str) -> list[str]:
    report = read_weekly(text)
    tables.weekly += [
        (report.week_end, v.week_end, v.measure, v.unit, v.cases, v.starred, v.check,
         row.uploaded_at, row.sha256)
        for v in report.values
    ]  # fmt: skip
    return [*report.notes, *_date_note(report.week_end, row)]


def _add_daily(tables: CaseTables, row: ManifestRow, text: str) -> list[str]:
    report = read_daily(text)
    tables.daily += [
        (report.as_of, unit, cases, report.check, row.uploaded_at, row.sha256)
        for unit, cases in report.cumulative.items()
    ]
    return [*report.notes, *_date_note(report.as_of, row)]


def _date_note(inside: date, row: ManifestRow) -> list[str]:
    if inside.isoformat() == row.period_end:
        return []
    return [f"file name says {row.period_end}, document says {inside}; using the document"]


def write_csv(path: Path, header: Sequence[str], rows: Iterable[Sequence[object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def latest_weekly(path: Path) -> dict[date, dict[str, int]]:
    """Read the newest bulletin value for each week and unit. Skip failed checks."""
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as handle:
        rows = sorted(csv.DictReader(handle), key=lambda r: r["available_at"])
    latest: dict[date, dict[str, int]] = defaultdict(dict)
    for row in rows:
        if row["measure"] == "weekly" and row["check"] != Check.MISMATCH:
            latest[date.fromisoformat(row["week_end"])][row["unit"]] = int(row["cases"])
    return dict(latest)


@dataclass(frozen=True)
class Comparison:
    """How well weekly counts rebuilt from daily updates match the bulletins."""

    weeks: int
    pairs: int
    exact: int
    within_5_percent_or_2: int
    daily_total: int
    bulletin_total: int
    median_days_earlier: float


def compare(tables: CaseTables) -> Comparison:
    """Rebuild each week as Sunday's running total minus the previous Sunday's.

    Both use the first version published, which is what a live forecast would see.
    Only weeks with a good daily report on both Sundays can be compared.
    """
    daily: dict[date, dict[str, int]] = {}
    daily_time: dict[date, str] = {}
    for as_of, unit, cases, check, available_at, _ in sorted(tables.daily, key=lambda r: str(r[4])):
        assert isinstance(as_of, date) and isinstance(cases, int)
        if check != Check.OK or daily_time.setdefault(as_of, str(available_at)) != available_at:
            continue
        counts = daily.setdefault(as_of, defaultdict(int))
        counts[weekly_unit_of(str(unit))] += cases

    weekly: dict[date, dict[str, int]] = {}
    weekly_time: dict[date, str] = {}
    for report_end, week_end, measure, unit, cases, _, check, available_at, _ in sorted(
        tables.weekly, key=lambda r: str(r[7])
    ):
        assert isinstance(week_end, date) and isinstance(cases, int)
        if measure != "weekly" or report_end != week_end or check != Check.OK:
            continue
        if weekly_time.setdefault(week_end, str(available_at)) == available_at:
            weekly.setdefault(week_end, {})[str(unit)] = cases

    pairs: list[tuple[int, int]] = []
    earlier: list[float] = []
    for week_end, bulletin in weekly.items():
        before = week_end - timedelta(days=7)
        if week_end not in daily or before not in daily:
            continue
        pairs += [(daily[week_end][u] - daily[before][u], bulletin[u]) for u in bulletin]
        earlier.append(_days_between(daily_time[week_end], weekly_time[week_end]))
    return Comparison(
        weeks=len(earlier),
        pairs=len(pairs),
        exact=sum(a == b for a, b in pairs),
        within_5_percent_or_2=sum(abs(a - b) <= max(2, 0.05 * b) for a, b in pairs),
        daily_total=sum(a for a, _ in pairs),
        bulletin_total=sum(b for _, b in pairs),
        median_days_earlier=statistics.median(earlier) if earlier else 0.0,
    )


# Earlier bulletins were mostly uploaded together on 3 June 2026.
FIRST_REAL_UPLOAD = date(2026, 5, 31)


def publication_delays(tables: CaseTables, since: date = FIRST_REAL_UPLOAD) -> list[float]:
    """Days from the end of each week (Sunday midnight, Sri Lanka) to its first bulletin."""
    first: dict[date, str] = {}
    for report_end, *_, available_at, _ in tables.weekly:
        assert isinstance(report_end, date)
        if report_end >= since:
            first[report_end] = min(first.get(report_end, str(available_at)), str(available_at))
    return [_days_between(f"{end}T18:30:00Z", upload) for end, upload in sorted(first.items())]


def _days_between(start: str, end: str) -> float:
    delta = datetime.fromisoformat(end) - datetime.fromisoformat(start)
    return delta.total_seconds() / 86400

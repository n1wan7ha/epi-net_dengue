"""Check the bulletin reader against a person reading the same cells.

A fixed random sample of Table 1 cells is written to a sheet without the
values the program read, so the person is not led by them. Scoring compares
the two and gives an exact upper limit for the error rate.
"""

from __future__ import annotations

import csv
import math
import random
import shutil
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from epinet.build_cases import distinct_documents
from epinet.ingest.ndcu import archive_path, file_name, read_manifest
from epinet.readers.weekly import table_columns
from epinet.units import WEEKLY_UNITS

SEED = 20261215
# Bulletins available when the sample was drawn. Later ones must not change it.
LAST_REPORT = date(2026, 12, 6)
SHEET_HEADER = (
    "id", "file", "row", "column", "column_heading", "you_read",
    "source_name", "sha256", "measure", "week_end",
)  # fmt: skip


def column_heading(report_week: date, column: int) -> str:
    """Describe column 1-6 of Table 1 the way the bulletin prints it."""
    columns = table_columns(report_week)
    measure, end = columns[column - 1]
    if measure == "cumulative":
        return f"Up to week {report_week.isocalendar()[1]:02d}, {end.year}"
    # Columns 1-2 and 3-4 share a heading: "2025", or "2024/2025" in week 1.
    first = 1 if column <= 2 else 3
    years = sorted({columns[i][1].isocalendar()[0] for i in (first - 1, first)})
    return f"{'/'.join(map(str, years))}, week {end.isocalendar()[1]:02d}"


def _position(value: dict[str, str]) -> tuple[int, int]:
    """Row and column (both 1-based) of a stored value in Table 1."""
    columns = table_columns(date.fromisoformat(value["report_week_end"]))
    key = (value["measure"], date.fromisoformat(value["week_end"]))
    return WEEKLY_UNITS.index(value["unit"]) + 1, columns.index(key) + 1  # type: ignore[arg-type]


def make(
    weekly_csv: Path,
    manifest_path: Path,
    raw_dir: Path,
    out_dir: Path,
    *,
    reports: int = 30,
    per_report: int = 20,
    seed: int = SEED,
) -> int:
    """Choose the cells, write out_dir/sheet.csv and copy the bulletins. Returns the cell count."""
    manifest = read_manifest(manifest_path)
    documents = {row.sha256: row for row in distinct_documents(manifest, "weekly")}
    values_by_file: dict[str, list[dict[str, str]]] = defaultdict(list)
    with weekly_csv.open(encoding="utf-8") as handle:
        for value in csv.DictReader(handle):
            if date.fromisoformat(value["report_week_end"]) <= LAST_REPORT:
                values_by_file[value["sha256"]].append(value)

    chooser = random.Random(seed)
    chosen = chooser.sample(sorted(values_by_file), reports)
    chosen.sort(key=lambda sha: (values_by_file[sha][0]["report_week_end"], sha))
    names = _short_names([(sha, values_by_file[sha][0]["report_week_end"]) for sha in chosen])

    out_dir.mkdir(parents=True, exist_ok=True)
    rows: list[tuple[object, ...]] = []
    for sha in chosen:
        values = sorted(values_by_file[sha], key=_position)
        report_week = date.fromisoformat(values[0]["report_week_end"])
        for value in sorted(chooser.sample(values, per_report), key=_position):
            _, column = _position(value)
            rows.append(
                (len(rows) + 1, names[sha], value["unit"], column,
                 column_heading(report_week, column), "", file_name(documents[sha].url),
                 sha, value["measure"], value["week_end"])
            )  # fmt: skip
        shutil.copyfile(archive_path(raw_dir, documents[sha]), out_dir / names[sha])

    # utf-8-sig so that Excel opens it correctly.
    with (out_dir / "sheet.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(SHEET_HEADER)
        writer.writerows(rows)
    return len(rows)


def _short_names(files: list[tuple[str, str]]) -> dict[str, str]:
    """week-09.pdf, or week-45-a.pdf and week-45-b.pdf when a bulletin was replaced."""
    by_week: dict[str, list[str]] = defaultdict(list)
    for sha, report_week in files:
        by_week[report_week].append(sha)
    names: dict[str, str] = {}
    for report_week, shas in by_week.items():
        week = date.fromisoformat(report_week).isocalendar()[1]
        for index, sha in enumerate(shas):
            suffix = f"-{'abcdefgh'[index]}" if len(shas) > 1 else ""
            names[sha] = f"week-{week:02d}{suffix}.pdf"
    return names


@dataclass(frozen=True)
class Disagreement:
    id: str
    file: str
    row: str
    column: str
    you_read: str
    program_read: str


@dataclass(frozen=True)
class Score:
    checked: int
    agree: int
    blank: int
    disagreements: tuple[Disagreement, ...]

    @property
    def errors(self) -> int:
        return self.checked - self.agree

    def error_upper_limit(self, confidence: float = 0.95) -> float:
        return error_upper_limit(self.errors, self.checked, confidence)


def parse_entry(text: str) -> tuple[int, bool] | None:
    """Read what the person typed: 1,234 or 12* or Nil or -. None if blank."""
    text = text.strip().replace(",", "").replace(" ", "")
    if not text:
        return None
    starred = text.endswith("*")
    text = text.rstrip("*")
    if text.lower() in ("nil", "ni", "-", ""):
        return 0, starred
    return int(text), starred


def score(sheet: Path, weekly_csv: Path) -> Score:
    """Compare a filled sheet with the values the program read."""
    program: dict[tuple[str, str, str, str], tuple[int, bool]] = {}
    with weekly_csv.open(encoding="utf-8") as handle:
        for value in csv.DictReader(handle):
            key = (value["sha256"], value["unit"], value["measure"], value["week_end"])
            program[key] = (int(value["cases"]), value["starred"] == "True")

    checked = agree = blank = 0
    disagreements: list[Disagreement] = []
    with sheet.open(encoding="utf-8-sig") as handle:
        for cell in csv.DictReader(handle):
            try:
                entry = parse_entry(cell["you_read"])
            except ValueError:
                entry = (-1, False)  # not a number: counts as a disagreement to look at
            if entry is None:
                blank += 1
                continue
            checked += 1
            key = (cell["sha256"], cell["row"], cell["measure"], cell["week_end"])
            read = program.get(key)
            if read == entry:
                agree += 1
                continue
            shown = "missing" if read is None else f"{read[0]}{'*' if read[1] else ''}"
            disagreements.append(
                Disagreement(cell["id"], cell["file"], cell["row"], cell["column"],
                             cell["you_read"].strip(), shown)
            )  # fmt: skip
    return Score(checked, agree, blank, tuple(disagreements))


def error_upper_limit(errors: int, checked: int, confidence: float = 0.95) -> float:
    """Exact (Clopper-Pearson) one-sided upper limit for the error rate."""
    if checked == 0:
        return 1.0
    if errors >= checked:
        return 1.0

    def at_most_errors(rate: float) -> float:
        return sum(
            math.comb(checked, k) * rate**k * (1 - rate) ** (checked - k) for k in range(errors + 1)
        )

    low, high = errors / checked, 1.0
    for _ in range(100):
        middle = (low + high) / 2
        if at_most_errors(middle) > 1 - confidence:
            low = middle
        else:
            high = middle
    return high

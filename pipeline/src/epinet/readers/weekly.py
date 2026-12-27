"""Read Table 1 of the NDCU Weekly Dengue Update."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from pdfplumber.page import Page

from epinet.readers import Check, ReadError
from epinet.units import WEEKLY_UNITS, canonical

Measure = Literal["weekly", "cumulative"]

_UNIT = "|".join(WEEKLY_UNITS)
_VALUE = r"(?:\d[\d,]*\*?|Nil?|-)"  # "Ni" is "Nil" cut off in the source
_ROW = re.compile(rf"\b({_UNIT}|Total)\*?((?:[ ]+{_VALUE}){{6}})(?=\s|$)")
_WEEK = re.compile(r"\bWeek\s+(\d{1,2})\s*\([^)]*?(\d{4})\)")
_STATED_TOTAL = re.compile(r"week,?\s+([\d,]+)\s+suspected", re.IGNORECASE)
_CURRENT_WEEK = 3  # position of the newest week among the six columns


@dataclass(frozen=True)
class WeeklyValue:
    unit: str
    measure: Measure
    week_end: date  # Sunday
    cases: int
    starred: bool  # the source marks values it has revised
    check: Check


@dataclass(frozen=True)
class WeeklyReport:
    week_end: date
    values: tuple[WeeklyValue, ...]
    notes: tuple[str, ...]
    totals: tuple[int | None, ...]  # as printed, one for each column


def _number(token: str) -> int:
    return 0 if token == "-" or token.startswith("Ni") else int(token.strip("*").replace(",", ""))


def table_columns(week_end: date) -> list[tuple[Measure, date]]:
    """Describe the six columns, left to right.

    Last year's columns carry only a week number. We read it as an ISO week,
    the same calendar the bulletin uses for the current year.
    """
    year, week, _ = week_end.isocalendar()
    last_year = date.fromisocalendar(year - 1, week, 7)
    one_week = timedelta(days=7)
    return [
        ("weekly", last_year - one_week),
        ("weekly", last_year),
        ("weekly", week_end - one_week),
        ("weekly", week_end),
        ("cumulative", last_year),
        ("cumulative", week_end),
    ]


def row_boxes(page: Page) -> dict[str, tuple[float, float, float, float]]:
    """Where each row is printed: left, top, right, bottom in PDF points.

    Found with the same pattern that reads the numbers, so a box always marks
    the text that was read.
    """
    boxes = {}
    for hit in page.search(_ROW):
        name = hit["groups"][0]
        boxes[name if name == "Total" else canonical(name)] = (
            hit["x0"], hit["top"], hit["x1"], hit["bottom"],
        )  # fmt: skip
    return boxes


def read_weekly(text: str) -> WeeklyReport:
    """Read the text of page 1."""
    heading = _WEEK.search(text)
    if heading is None:
        raise ReadError("no week heading")
    week_end = date.fromisocalendar(int(heading[2]), int(heading[1]), 7)

    rows: dict[str, list[str]] = {}
    for match in _ROW.finditer(text):
        name = match[1] if match[1] == "Total" else canonical(match[1])
        if name in rows:
            raise ReadError(f"{name} appears twice")
        rows[name] = match[2].split()
    total = rows.pop("Total", None)
    if missing := set(WEEKLY_UNITS) - set(rows):
        raise ReadError(f"missing rows: {sorted(missing)}")

    columns = table_columns(week_end)
    checks: list[Check] = []
    notes: list[str] = []
    totals: list[int | None] = []
    for index, (measure, column_end) in enumerate(columns):
        added = sum(_number(tokens[index]) for tokens in rows.values())
        printed = _number(total[index]) if total else None
        if index == _CURRENT_WEEK and (stated := _STATED_TOTAL.search(text.replace("\n", " "))):
            stated_total = _number(stated[1])
            if printed is not None and printed != stated_total:
                notes.append(f"table total {printed} but the text says {stated_total}")
            printed = stated_total if printed is None else printed
        totals.append(printed)
        if printed is None:
            checks.append(Check.UNCHECKED)
            notes.append(f"{measure} to {column_end}: no readable total")
        elif added != printed:
            checks.append(Check.MISMATCH)
            notes.append(f"{measure} to {column_end}: rows add to {added}, total says {printed}")
        else:
            checks.append(Check.OK)

    values = tuple(
        WeeklyValue(
            unit=unit,
            measure=measure,
            week_end=column_end,
            cases=_number(rows[unit][index]),
            starred=rows[unit][index].endswith("*"),
            check=checks[index],
        )
        for unit in WEEKLY_UNITS
        for index, (measure, column_end) in enumerate(columns)
    )
    return WeeklyReport(week_end, values, tuple(notes), tuple(totals))

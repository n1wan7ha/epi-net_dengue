"""Read the NDCU daily update: cases since 1 January for each unit."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from epinet.readers import Check, ReadError
from epinet.units import DAILY_UNITS, canonical

_UNIT = "|".join(name.replace(" ", " ?") for name in DAILY_UNITS)
_ROW = re.compile(rf"\b({_UNIT})\s+(\d[\d,]*)\s+\d+(?:\.\d+)?\s*%", re.IGNORECASE)
_AS_OF = re.compile(r"As of\s+(\d{1,2})\.(\d{1,2})\.(\d{4})")


@dataclass(frozen=True)
class DailyReport:
    as_of: date  # counts include this whole day
    cumulative: dict[str, int]
    check: Check
    notes: tuple[str, ...]


def read_daily(text: str) -> DailyReport:
    heading = _AS_OF.search(text)
    if heading is None:
        raise ReadError("no 'As of' date")
    as_of = date(int(heading[3]), int(heading[2]), int(heading[1]))

    cumulative: dict[str, int] = {}
    for match in _ROW.finditer(text):
        unit = canonical(match[1])
        if unit in cumulative:
            raise ReadError(f"{unit} appears twice")
        cumulative[unit] = int(match[2].replace(",", ""))
    if missing := set(DAILY_UNITS) - set(cumulative):
        raise ReadError(f"missing units: {sorted(missing)}")

    total = re.search(rf"^{as_of.year}\s+(\d[\d,]*)\b", text, re.MULTILINE)
    if total is None:
        return DailyReport(as_of, cumulative, Check.UNCHECKED, ("no readable total",))
    printed, added = int(total[1].replace(",", "")), sum(cumulative.values())
    if added != printed:
        note = f"units add to {added}, total says {printed}"
        return DailyReport(as_of, cumulative, Check.MISMATCH, (note,))
    return DailyReport(as_of, cumulative, Check.OK, ())

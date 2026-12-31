"""Official monthly totals, and two experimental corrections of the weekly history.

The weekly history misses many cases in some years, and in 2021 and 2022 many
large numbers seem to have lost their last digit (docs/decisions/0010). Two
corrections are tried, in an extra experiment outside the analysis plan:

- "masked": weeks that are clearly broken count as missing.
- "scaled": each month is raised or lowered to its official total.

The main model uses neither. The history file itself is never changed.
"""

from __future__ import annotations

import csv
import hashlib
import io
import math
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from collections.abc import Iterable
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

import httpx

from epinet.ingest.history import HistoryError
from epinet.ingest.ndcu import save
from epinet.units import district_of

Correction = Literal["masked", "scaled"]
Adjust = dict[tuple[date, str], float]  # factor by week end and district; NaN means missing

NATIONAL = "Sri Lanka"
LAST_MONTH = date(2023, 12, 1)  # from 2024 the weekly history agrees with the totals
BROKEN_MONTH = 0.6  # the country's weeks add up to less than this share of the total
CUT_SHARE, CUT_EXPECTED = 0.2, 100.0  # under a fifth of the cases a big week should have
SMOOTH = 5.0  # added to both sides, so months with few cases move little
FACTORS = (0.5, 10.0)

# Archives with the SHA-256 of the data file inside. None is copied into this repository.
FILES = {
    # Epidemiology Unit, by district, 2010-2020. For educational use only.
    "district-2010-2020": (
        "https://www.kaggle.com/api/v1/datasets/download/sadaruwan/sri-lanka-dengue-cases-2010-2020",
        "790d5fba03c2dff1a20b1580fb66d3d27685ae9fb6b1d101bee5ed0bd2cb2bf2",
    ),
    # NDCU, by district, 2019-2021. CC BY 4.0.
    "district-2019-2021": (
        "https://www.kaggle.com/api/v1/datasets/download/hiruranasinghe/dengue-dataset-with-weather-data-2019-2021",
        "70e4b3997d6faebf89b96f0307526af2649fb94ee1b0888c1a8aec136f524494",
    ),
    # OpenDengue V1.4, national. Monthly rows for 2022 come from the Ministry of
    # Health and for 2023 from the WHO.
    "national": (
        "https://ndownloader.figshare.com/files/72443866",
        "5c4c71440cdc0cc45ab6cff3984957ca68398efc3d33852d09c9e2c95295eda4",
    ),
}
_SPELLING = {
    "N eliya": "Nuwara Eliya",
    "Kegalla": "Kegalle",
    "Vauniya": "Vavuniya",
    "Mulative": "Mullaitivu",
    "Puttalama": "Puttalam",
    "Battocolo": "Batticaloa",
    "Killinochchi": "Kilinochchi",
    "Kalminai": "Ampara",
    "Anuradapura": "Anuradhapura",
    "Hambanthota": "Hambantota",
    "Moneragala": "Monaragala",
    "NuwaraEliya": "Nuwara Eliya",
    "Rathnapura": "Ratnapura",
    "Apura": "Anuradhapura",
    "Mullativu": "Mullaitivu",
}


def download(client: httpx.Client, raw_dir: Path) -> dict[str, bytes]:
    """Each data file, fetched once and checked against its known hash."""
    found = {}
    for name, (url, sha) in FILES.items():
        target = raw_dir / sha
        if not target.exists():
            response = client.get(url)
            response.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
                content = archive.read(archive.namelist()[0])
            if hashlib.sha256(content).hexdigest() != sha:
                raise HistoryError(f"The file {name} is not the version we checked")
            save(target, content)
        found[name] = target.read_bytes()
    return found


def sheet_rows(content: bytes) -> list[list[str]]:
    """The first sheet of a workbook as text. Enough for one plain table."""
    space = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with zipfile.ZipFile(io.BytesIO(content)) as book:
        shared = [
            "".join(part.text or "" for part in item.iter(f"{space}t"))
            for item in ET.fromstring(book.read("xl/sharedStrings.xml"))
        ]
        sheet = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
    rows = []
    for row in sheet.iter(f"{space}row"):
        cells = {}
        for cell in row.iter(f"{space}c"):
            value = cell.find(f"{space}v")
            column = re.sub(r"\d", "", cell.get("r", ""))
            text = value.text if value is not None and value.text else ""
            cells[column] = shared[int(text)] if cell.get("t") == "s" and text else text
        rows.append([cells.get(column, "") for column in ("A", "B", "C")])
    return rows


def _add(totals: dict[tuple[date, str], float], month: date, name: str, count: str) -> None:
    if count:
        name = name.strip()
        totals[month, district_of(_SPELLING.get(name, name))] += float(count)


def parse(files: dict[str, bytes]) -> dict[tuple[date, str], tuple[float, str]]:
    """Cases by month and district (or country), with the file each came from."""
    early: dict[tuple[date, str], float] = defaultdict(float)
    for day, name, count in sheet_rows(files["district-2010-2020"])[1:]:
        if day:
            month = date(1899, 12, 30) + timedelta(days=int(float(day)))
            _add(early, month.replace(day=1), name, count)
    late: dict[tuple[date, str], float] = defaultdict(float)
    text = files["district-2019-2021"].decode("utf-8-sig")
    for row in csv.DictReader(io.StringIO(text)):
        if row["Year"] == "2021":
            _add(late, date(2021, int(row["Month"]), 1), row["District"], row["Cases"])

    result: dict[tuple[date, str], tuple[float, str]] = {}
    for source, totals in (("district-2010-2020", early), ("district-2019-2021", late)):
        country: dict[date, float] = defaultdict(float)
        for (month, district), cases in totals.items():
            result[month, district] = cases, source
            country[month] += cases
        result.update({(month, NATIONAL): (cases, source) for month, cases in country.items()})
    for row in csv.DictReader(io.StringIO(files["national"].decode("utf-8-sig"))):
        if row["adm_0_name"] != "SRI LANKA" or row["T_res"] != "Month":
            continue
        month = date.fromisoformat(row["calendar_start_date"])
        # January 2024 to November 2025 only show that the history is complete again.
        if date(2022, 1, 1) <= month < date(2025, 12, 1):
            result[month, NATIONAL] = float(row["dengue_total"]), "national"
    return result


def read(path: Path) -> dict[tuple[date, str], float]:
    with path.open(encoding="utf-8", newline="") as handle:
        return {
            (date.fromisoformat(row["month"]), row["area"]): float(row["cases"])
            for row in csv.DictReader(handle)
        }


def _middle_month(week_end: date) -> date:
    return (week_end - timedelta(days=3)).replace(day=1)


def _days_in(month: date) -> int:
    return ((month + timedelta(days=31)).replace(day=1) - month).days


def weekly_by_month(
    weeks: Iterable[tuple[date, str, float]],
) -> dict[tuple[date, str], float]:
    """Share each week evenly over its seven days and add the days up by month."""
    totals: dict[tuple[date, str], float] = defaultdict(float)
    for end, district, cases in weeks:
        for back in range(7):
            month = (end - timedelta(days=back)).replace(day=1)
            totals[month, district] += cases / 7
            totals[month, NATIONAL] += cases / 7
    return dict(totals)


def read_history(processed: Path) -> list[tuple[date, str, float]]:
    """Week end, district and cases, exactly as reported."""
    counts: dict[tuple[date, str], float] = defaultdict(float)
    with (processed / "history_weekly.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            end = date.fromisoformat(row["week_end"])
            counts[end, district_of(row["unit"])] += float(row["cases"])
    return [(end, district, cases) for (end, district), cases in counts.items()]


def adjustments(
    history: list[tuple[date, str, float]],
    official: dict[tuple[date, str], float],
    how: Correction,
) -> Adjust:
    """What to multiply each week by, for weeks up to the end of 2023.

    The totals are known only after their month. The factors are therefore fair
    for forecasts issued later, and the experiment scores only those.
    """
    mine = weekly_by_month(history)
    result: Adjust = {}
    for end, district, cases in history:
        month = _middle_month(end)
        country = official.get((month, NATIONAL))
        if month > LAST_MONTH or country is None:
            continue
        own = official.get((month, district))
        if how == "masked":
            expected = own * 7 / _days_in(month) if own is not None else 0.0
            cut = expected >= CUT_EXPECTED and cases < CUT_SHARE * expected
            if cut or mine[month, NATIONAL] < BROKEN_MONTH * country:
                result[end, district] = math.nan
        else:
            area = district if own is not None else NATIONAL
            factor = (official[month, area] + SMOOTH) / (mine[month, area] + SMOOTH)
            result[end, district] = min(max(factor, FACTORS[0]), FACTORS[1])
    return result

"""The 25 districts: codes, names in three languages, population and neighbours.

Codes and borders come from the OCHA boundary dataset (HDX, cod-ab-lka).
Populations are the 2012 and 2024 census totals (Department of Census and
Statistics, final 2024 report, Table 3.3). The boundary dataset cuts off longer
Sinhala and Tamil names, so those are written by hand. Areas are worked out from
the same boundaries and include lakes and lagoons.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from functools import cache
from importlib.resources import files


@dataclass(frozen=True)
class District:
    code: str
    old_code: str
    name: str
    name_si: str
    name_ta: str
    province: str
    population_2012: int
    population_2024: int
    area_km2: int
    neighbours: tuple[str, ...]


@cache
def districts() -> dict[str, District]:
    """Return the districts by English name."""
    text = files(__name__).joinpath("districts.csv").read_text(encoding="utf-8")
    return {
        row["name"]: District(
            code=row["code"],
            old_code=row["old_code"],
            name=row["name"],
            name_si=row["name_si"],
            name_ta=row["name_ta"],
            province=row["province"],
            population_2012=int(row["population_2012"]),
            population_2024=int(row["population_2024"]),
            area_km2=int(row["area_km2"]),
            neighbours=tuple(row["neighbours"].split("|")),
        )
        for row in csv.DictReader(text.splitlines())
    }

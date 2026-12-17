"""Load two monthly ocean indices that may act on dengue over several months.

El Nino: the Nino 3.4 anomaly from NOAA's Climate Prediction Center.
Indian Ocean Dipole: the Dipole Mode Index from NOAA's Physical Sciences Laboratory.
Both files hold today's version, and earlier versions are not published.
"""

from __future__ import annotations

from datetime import date

import httpx

NINO_URL = "https://www.cpc.ncep.noaa.gov/data/indices/sstoi.indices"
DIPOLE_URL = "https://psl.noaa.gov/data/timeseries/month/data/dmi.had.long.data"
FIRST_YEAR = 2005

Monthly = dict[date, float]


def parse_nino(text: str) -> Monthly:
    """Read lines of year, month, then value and anomaly for four regions."""
    header, *lines = text.strip().splitlines()
    if header.split()[-2:] != ["NINO3.4", "ANOM"]:
        raise ValueError("The El Nino file has changed its columns")
    rows = [line.split() for line in lines]
    return {date(int(r[0]), int(r[1]), 1): float(r[9]) for r in rows if int(r[0]) >= FIRST_YEAR}


def parse_dipole(text: str) -> Monthly:
    """Read lines of a year and twelve months. -9999 means no value yet."""
    months: Monthly = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 13 and parts[0].isdigit() and int(parts[0]) >= FIRST_YEAR:
            values = enumerate(map(float, parts[1:]), 1)
            months |= {date(int(parts[0]), month, 1): v for month, v in values if v > -99}
    if not months:
        raise ValueError("The dipole file has no values")
    return months


def download(client: httpx.Client) -> dict[str, Monthly]:
    files = {}
    for name, url, parse in (
        ("nino34", NINO_URL, parse_nino),
        ("dipole", DIPOLE_URL, parse_dipole),
    ):
        response = client.get(url)
        response.raise_for_status()
        files[name] = parse(response.text)
    return files

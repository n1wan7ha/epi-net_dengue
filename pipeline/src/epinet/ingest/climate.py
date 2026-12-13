"""Daily climate for each district, averaged over its area by Earth Engine.

Rain comes from two products. CHIRPS v3 uses rain gauges but arrives weeks late.
ERA5-Land is less exact but arrives in days, so a live forecast can use it.
Temperature and humidity come from ERA5-Land. Days are UTC days.
"""

from __future__ import annotations

import json
import math
import statistics
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from importlib.resources import files
from pathlib import Path
from typing import Any

from epinet.ingest.ndcu import save
from epinet.units import DISTRICTS

START = date(2006, 1, 1)
# Earth Engine returns at most 5,000 rows at once: 25 districts x 180 days.
CHUNK_DAYS = 180


@dataclass(frozen=True)
class Product:
    key: str
    collection: str
    bands: tuple[str, ...]
    scale_metres: float


CHIRPS = Product("chirps", "UCSB-CHC/CHIRPS/V3/DAILY_SAT", ("precipitation",), 5566)
ERA5_LAND = Product(
    "era5_land",
    "ECMWF/ERA5_LAND/DAILY_AGGR",
    (
        "temperature_2m",
        "temperature_2m_min",
        "temperature_2m_max",
        "dewpoint_temperature_2m",
        "total_precipitation_sum",
    ),
    11132,
)

# One row per district and day: {"date", "name", and each band}.
Rows = list[dict[str, Any]]
Fetch = Callable[[Product, date, date], Rows]

HEADER = (
    "date", "district", "rain_chirps_mm", "rain_era5_mm", "temp_mean_c", "temp_min_c",
    "temp_max_c", "dewpoint_c", "humidity_pct",
)  # fmt: skip


class ClimateError(RuntimeError):
    """Earth Engine returned something we cannot trust."""


def earth_engine(project: str) -> Fetch:
    """Connect to Earth Engine and return a function that fetches district means."""
    import ee

    ee.Initialize(project=project)
    shapes = json.loads(files("epinet.reference").joinpath("districts.geojson").read_text("utf-8"))
    districts = ee.FeatureCollection(shapes)

    def fetch(product: Product, start: date, end: date) -> Rows:
        images = (
            ee.ImageCollection(product.collection)
            .filterDate(start.isoformat(), end.isoformat())
            .select(list(product.bands))
        )

        def means(image: Any) -> Any:
            day = image.date().format("YYYY-MM-dd")
            # A reducer names a single band "mean", so name every output ourselves.
            reducer = ee.Reducer.mean().forEach(list(product.bands))
            return image.reduceRegions(districts, reducer, product.scale_metres).map(
                lambda f: ee.Feature(None, f.toDictionary()).set("date", day)
            )

        found = images.map(means).flatten().getInfo()
        return [feature["properties"] for feature in found["features"]]

    return fetch


def chunks(start: date, stop: date) -> Iterator[tuple[date, date]]:
    """Split [start, stop) into fixed pieces, so finished pieces can be kept."""
    while start < stop:
        end = start + timedelta(days=CHUNK_DAYS)
        yield start, end
        start = end


def check(product: Product, rows: Rows, start: date, end: date) -> date | None:
    """Reject gaps and missing values. Return the last day present, if any."""
    names: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        names[row["date"]].add(row["name"])
        if missing := [band for band in product.bands if row.get(band) is None]:
            raise ClimateError(f"{product.key} {row['date']} {row['name']}: no {missing}")
    if not names:
        return None
    last = date.fromisoformat(max(names))
    expected = {(start + timedelta(days=i)).isoformat() for i in range((last - start).days + 1)}
    if last >= end or set(names) != expected:
        raise ClimateError(f"{product.key}: days are missing after {start}")
    if len(rows) != len(expected) * len(DISTRICTS) or any(
        found != set(DISTRICTS) for found in names.values()
    ):
        raise ClimateError(f"{product.key}: districts are missing after {start}")
    return last


def download(fetch: Fetch, raw_dir: Path, today: date) -> dict[str, date]:
    """Fetch what we lack. Return the last day of each product.

    A finished piece is kept. The newest piece is fetched again every time, and
    its retrieval time is stored, because recent values can still change.
    """
    newest: dict[str, date] = {}
    for product in (CHIRPS, ERA5_LAND):
        for start, end in chunks(START, today):
            path = raw_dir / product.key / f"{start}.json"
            if path.exists():
                rows = json.loads(path.read_text(encoding="utf-8"))["rows"]
                last = check(product, rows, start, end)
                if last == end - timedelta(days=1):
                    newest[product.key] = last
                    continue
            rows = fetch(product, start, end)
            last = check(product, rows, start, end)
            if last is None:
                break
            newest[product.key] = last
            content = {
                "collection": product.collection,
                "retrieved_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "rows": rows,
            }
            save(path, json.dumps(content).encode())
            if last < end - timedelta(days=1):
                break
    return newest


def relative_humidity(temp_c: float, dewpoint_c: float) -> float:
    """Magnus formula. Uses daily means, so it is close but not exact."""

    def pressure(t: float) -> float:
        return math.exp(17.625 * t / (243.04 + t))

    return min(100.0, 100 * pressure(dewpoint_c) / pressure(temp_c))


def table(raw_dir: Path) -> Iterable[tuple[object, ...]]:
    """Join both products into one row per day and district."""
    joined: dict[tuple[str, str], dict[str, float]] = defaultdict(dict)
    for product in (CHIRPS, ERA5_LAND):
        for path in sorted((raw_dir / product.key).glob("*.json")):
            for row in json.loads(path.read_text(encoding="utf-8"))["rows"]:
                joined[row["date"], row["name"]].update(
                    # A dry day arrives as the whole number 0.
                    {b: float(row[b]) for b in product.bands}
                )
    for (day, name), v in sorted(joined.items()):
        era5: tuple[object, ...] = ("",) * 6
        if "temperature_2m" in v:
            mean, low, high, dew = (v[b] - 273.15 for b in ERA5_LAND.bands[:4])
            # Tiny negative rain values come from how the source files are packed.
            rain = max(0.0, v["total_precipitation_sum"] * 1000)
            numbers = (rain, mean, low, high, dew, relative_humidity(mean, dew))
            era5 = tuple(round(n, 2) for n in numbers)
        chirps = round(v["precipitation"], 2) if "precipitation" in v else ""
        yield (day, name, chirps, *era5)


def rain_agreement(rows: Iterable[tuple[object, ...]]) -> dict[str, float]:
    """Correlate weekly rain (Monday to Sunday) from the two products, by district."""
    weeks: dict[tuple[str, date], list[tuple[float, float]]] = defaultdict(list)
    for day_text, name, chirps, era5, *_ in rows:
        if isinstance(chirps, float) and isinstance(era5, float):
            day = date.fromisoformat(str(day_text))
            weeks[str(name), day - timedelta(days=day.weekday())].append((chirps, era5))
    totals: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for (name, _), days in weeks.items():
        if len(days) == 7:
            totals[name].append((sum(c for c, _ in days), sum(e for _, e in days)))
    return {
        name: statistics.correlation(*zip(*pairs, strict=True)) for name, pairs in totals.items()
    }

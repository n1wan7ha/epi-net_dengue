"""Hospitals for the public app's "nearest hospitals" list, from OpenStreetMap.

There is no official list of Sri Lankan hospitals with locations, so we use
OpenStreetMap (ODbL: the file must credit "OpenStreetMap contributors" and stay
under the ODbL). Entries tagged amenity=hospital are kept if they have a name and
the name does not mark a place a dengue patient should not be sent to first
(Ayurvedic, mental health, dental, eye, MOH offices, clinics and dispensaries,
a ward or unit inside a larger hospital, forces, police and prison hospitals, or health
programmes, offices and centres).
The same hospital mapped twice within 300 m is kept once, with its best-tagged copy.

The list is fetched once with one Overpass query and saved in the web app, so
visitors' browsers never contact OpenStreetMap and their location never leaves
the device.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass
from importlib.resources import files
from typing import Any

import httpx

OVERPASS = "https://overpass-api.de/api/interpreter"
QUERY = (
    '[out:json][timeout:120];area["ISO3166-1"="LK"][admin_level=2]->.a;'
    '(nwr["amenity"="hospital"](area.a););out center tags;'
)
NEAR_METRES = 300.0

_SKIP = re.compile(
    r"a[iy]?urved|siddha|unani|homeo|mental|psychiat|dental|\bdent\b|veterinar|animal|\beye\b|"
    r"optical|clinic|dispens|\bunit\b|\bward\b|channel|\blab|pharm|nursing home|elders|"
    r"rehab|blood|\bpmcu\b|medical cent(re|er)|\bmoh\b|aesthetic|\barmy\b|\bnavy\b|naval|"
    r"air force|military|police|prison|programme|program\b|\bstd\b|\baids\b|specialist cent|"
    r"\bcentre\b|\bcenter\b|campus|faculty|office",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Hospital:
    name: str
    name_si: str
    name_ta: str
    lat: float
    lon: float
    district: str
    osm: str


def _point(element: dict[str, Any]) -> tuple[float, float] | None:
    if "lat" in element:
        return float(element["lat"]), float(element["lon"])
    centre = element.get("center")
    if centre:
        return float(centre["lat"]), float(centre["lon"])
    return None


def _inside(lon: float, lat: float, ring: list[list[float]]) -> bool:
    """Ray casting: is the point inside one ring of a polygon?"""
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _polygons(geometry: dict[str, Any]) -> list[list[list[list[float]]]]:
    if geometry["type"] == "Polygon":
        return [geometry["coordinates"]]
    return list(geometry["coordinates"])


def district_of(lat: float, lon: float, shapes: list[tuple[str, Any]]) -> str | None:
    """The code of the district that contains the point, if any."""
    for code, geometry in shapes:
        for polygon in _polygons(geometry):
            outer, *holes = polygon
            if _inside(lon, lat, outer) and not any(_inside(lon, lat, h) for h in holes):
                return code
    return None


def _shapes() -> list[tuple[str, Any]]:
    text = files("epinet.reference").joinpath("districts.geojson").read_text(encoding="utf-8")
    return [(f["properties"]["code"], f["geometry"]) for f in json.loads(text)["features"]]


def metres(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Great-circle distance between two (lat, lon) points."""
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * 6_371_000 * math.asin(math.sqrt(h))


def clean(elements: list[dict[str, Any]], shapes: list[tuple[str, Any]]) -> list[Hospital]:
    """Keep named, suitable hospitals inside Sri Lanka, once each."""
    kept: list[Hospital] = []
    # The best-tagged copy of a hospital mapped twice is the one kept.
    ordered = sorted(elements, key=lambda e: (-len(e.get("tags", {})), e["type"], e["id"]))
    for element in ordered:
        tags = element.get("tags", {})
        name = " ".join(str(tags.get("name", "")).split())
        point = _point(element)
        if not name or point is None or _SKIP.search(name) or _SKIP.search(tags.get("name:en", "")):
            continue
        code = district_of(*point, shapes)
        if code is None:
            continue
        if any(
            h.name.casefold() == name.casefold() and metres((h.lat, h.lon), point) < NEAR_METRES
            for h in kept
        ):
            continue
        kept.append(
            Hospital(
                name=name,
                name_si=" ".join(str(tags.get("name:si", "")).split()),
                name_ta=" ".join(str(tags.get("name:ta", "")).split()),
                lat=round(point[0], 5),
                lon=round(point[1], 5),
                district=code,
                osm=f"{element['type']}/{element['id']}",
            )
        )
    return sorted(kept, key=lambda h: (h.district, h.name))


def fetch(client: httpx.Client) -> dict[str, Any]:
    response = client.post(OVERPASS, data={"data": QUERY}, timeout=180)
    response.raise_for_status()
    result: dict[str, Any] = response.json()
    return result


def content(raw: dict[str, Any]) -> dict[str, Any]:
    from epinet.reference import districts

    hospitals = clean(raw["elements"], _shapes())
    return {
        "schema": 1,
        "osm_base": raw.get("osm3s", {}).get("timestamp_osm_base"),
        "licence": "ODbL 1.0, © OpenStreetMap contributors",
        "districts": {
            d.code: {"en": d.name, "si": d.name_si, "ta": d.name_ta}
            for d in sorted(districts().values(), key=lambda d: d.name)
        },
        "hospitals": [asdict(h) for h in hospitals],
    }

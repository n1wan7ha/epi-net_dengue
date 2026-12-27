"""Schools in Sri Lanka, from OpenStreetMap, for the "within 200 m of a school" flag.

Mosquitoes that spread dengue (Aedes aegypti) rarely fly farther than about 100 m, and
children spend most of the day at school, so a breeding site near a school is dealt with
first (Contextual Report: 200 m school buffers). There is no public official list of
school locations, so we use OpenStreetMap: one Overpass query, saved once in
api/mock/schools.geojson and committed. The data is under the ODbL, so the file credits
"OpenStreetMap contributors" and stays under the ODbL.

A school mapped as an area is kept as its centre point. That is simpler, and the 200 m
buffer is wider than most school grounds, but a large campus may be flagged a little late
at its edges: the report says so.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

OVERPASS = "https://overpass-api.de/api/interpreter"
QUERY = (
    '[out:json][timeout:180];area["ISO3166-1"="LK"][admin_level=2]->.a;'
    '(nwr["amenity"="school"](area.a););out center tags;'
)
ATTRIBUTION = "© OpenStreetMap contributors, ODbL 1.0 (https://www.openstreetmap.org/copyright)"
SCHOOLS = Path(__file__).resolve().parents[2] / "mock" / "schools.geojson"
NEAR_METRES = 200


def _point(element: dict[str, Any]) -> tuple[float, float] | None:
    if "lat" in element:
        return float(element["lon"]), float(element["lat"])
    centre = element.get("center")
    if centre:
        return float(centre["lon"]), float(centre["lat"])
    return None


def features(elements: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One GeoJSON point per school, in a fixed order so the file only changes with OSM."""
    out: list[dict[str, Any]] = []
    for e in elements:
        point = _point(e)
        if point is None:
            continue
        tags = e.get("tags", {})
        name = tags.get("name:en") or tags.get("name") or ""
        out.append(
            {
                "type": "Feature",
                "properties": {"osm": f"{e['type']}/{e['id']}", "name": name.strip()},
                "geometry": {
                    "type": "Point",
                    "coordinates": [round(point[0], 6), round(point[1], 6)],
                },
            }
        )
    out.sort(key=lambda f: f["properties"]["osm"])
    return out


def fetch() -> list[dict[str, Any]]:
    body = urllib.parse.urlencode({"data": QUERY}).encode()
    request = urllib.request.Request(
        OVERPASS, data=body, headers={"User-Agent": "epinet-demo/0.1 (school list, run by hand)"}
    )
    with urllib.request.urlopen(request, timeout=240) as response:
        data: dict[str, Any] = json.load(response)
    elements: list[dict[str, Any]] = data["elements"]
    return elements


def build(out: Path = SCHOOLS) -> int:
    found = features(fetch())
    if len(found) < 1000:
        raise RuntimeError(f"Only {len(found)} schools came back: Overpass may have cut the answer")
    collection = {"type": "FeatureCollection", "attribution": ATTRIBUTION, "features": found}
    out.write_text(
        json.dumps(collection, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    return len(found)

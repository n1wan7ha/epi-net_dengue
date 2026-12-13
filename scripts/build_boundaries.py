# /// script
# requires-python = ">=3.12"
# dependencies = ["pyproj>=3.7", "shapely>=2.1"]
# ///
"""Make a small boundary file for the 25 districts from the official one.

Shared borders are simplified together, so no gaps or overlaps appear.
Download lka_admin_boundaries.geojson.zip from
https://data.humdata.org/dataset/cod-ab-lka (OCHA, CC BY-IGO), then run:

    uv run scripts/build_boundaries.py path/to/lka_admin_boundaries.geojson.zip
"""

import json
import sys
import zipfile
from pathlib import Path

from pyproj import Transformer
from shapely import coverage_invalid_edges, coverage_simplify, set_precision, transform
from shapely.geometry import mapping, shape

TARGET = Path(__file__).parents[1] / "pipeline/src/epinet/reference/districts.geojson"
TOLERANCE_METRES = 300

to_metres = Transformer.from_crs(4326, 5234, always_xy=True).transform
to_degrees = Transformer.from_crs(5234, 4326, always_xy=True).transform
with zipfile.ZipFile(sys.argv[1]) as archive:
    features = json.loads(archive.read("lka_admin2.geojson"))["features"]

full = [transform(shape(f["geometry"]), to_metres, interleaved=False) for f in features]
small = coverage_simplify(full, TOLERANCE_METRES)
print("Broken shared borders:", sum(not e.is_empty for e in coverage_invalid_edges(small)))
worst = max(abs(s.area / f.area - 1) for s, f in zip(small, full, strict=True))
print(f"Largest change in a district's area: {worst:.2%}")

collection = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "properties": {
                "code": f["properties"]["adm2_pcode"],
                "name": f["properties"]["adm2_name"],
            },
            "geometry": mapping(set_precision(transform(s, to_degrees, interleaved=False), 1e-5)),
        }
        for f, s in zip(features, small, strict=True)
    ],
}
TARGET.write_text(json.dumps(collection, separators=(",", ":")) + "\n", encoding="utf-8")
print(f"Saved {TARGET.name}: {TARGET.stat().st_size / 1024:.0f} KB")

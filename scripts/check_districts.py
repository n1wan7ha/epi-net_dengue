# /// script
# requires-python = ">=3.12"
# dependencies = ["pyproj>=3.7", "shapely>=2"]
# ///
"""Check district codes and neighbours against the official boundaries.

Download lka_admin_boundaries.geojson.zip from
https://data.humdata.org/dataset/cod-ab-lka, then run:

    uv run scripts/check_districts.py path/to/lka_admin_boundaries.geojson.zip
"""

import csv
import json
import sys
import zipfile
from pathlib import Path

from pyproj import Transformer
from shapely import transform
from shapely.geometry import shape

TABLE = Path(__file__).parents[1] / "pipeline/src/epinet/reference/districts.csv"

to_metres = Transformer.from_crs(4326, 5234, always_xy=True).transform
with zipfile.ZipFile(sys.argv[1]) as archive:
    features = json.loads(archive.read("lka_admin2.geojson"))["features"]
codes = {f["properties"]["adm2_name"]: f["properties"]["adm2_pcode"] for f in features}
shapes = {
    f["properties"]["adm2_name"]: transform(shape(f["geometry"]), to_metres, interleaved=False)
    for f in features
}

with TABLE.open(encoding="utf-8", newline="") as handle:
    rows = {row["name"]: row for row in csv.DictReader(handle)}
problems = [] if rows.keys() == codes.keys() else ["District names differ"]
for name in rows.keys() & codes.keys():
    # Neighbours share a border line, not only a corner point.
    touching = {
        other
        for other in shapes
        if other != name and shapes[name].boundary.intersection(shapes[other].boundary).length > 0
    }
    if rows[name]["code"] != codes[name]:
        problems.append(f"{name}: code should be {codes[name]}")
    if touching != set(rows[name]["neighbours"].split("|")):
        problems.append(f"{name}: neighbours should be {sorted(touching)}")

print("\n".join(problems) or f"All {len(rows)} districts match the boundaries")
sys.exit(bool(problems))

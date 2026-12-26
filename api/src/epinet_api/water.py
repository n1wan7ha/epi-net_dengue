"""Water in Sri Lanka, so mock reports are placed on land.

The district shapes include lagoons, reservoirs and a little sea, so a random point inside
a district can fall in water (Kilinochchi's mock tasks were in the Jaffna lagoon). This
takes the water polygons from the offline map (OpenStreetMap, through Protomaps), merges
them, keeps what lies inside the districts, drops water smaller than MIN_AREA_M2, and
writes one small GeoJSON file that the seed reads. CI and the seed never need the map.

GDAL (a pinned Docker image) only reads the map file; PostGIS does the geometry, because
the map's tiles cut every lake at tile edges and mix lines with polygons.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import psycopg

ZOOM = 10  # enough for water of 10 hectares; small tanks appear only at higher zoom
MIN_AREA_M2 = 100_000  # 10 hectares: a tank about 300 m across
SIMPLIFY_DEG = 0.0003  # about 30 m, the same as the shore margin in mock.py
GDAL_IMAGE = (  # GDAL 3.13.4, ubuntu-small
    "ghcr.io/osgeo/gdal@sha256:8e046b5a136714258d371e3b6b56a231832654ed05bf101a116d92db1effa1bf"
)
ATTRIBUTION = "© OpenStreetMap contributors (ODbL), through Protomaps"


def _host(path: Path) -> str:
    """A folder path Docker Desktop can mount, on Windows too."""
    return path.resolve().as_posix()


def read_map(pmtiles: Path) -> list[dict[str, Any]]:
    """Every polygon in the map's water layer at ZOOM (reefs left out), in WGS 84."""
    with tempfile.TemporaryDirectory() as out:
        subprocess.run(
            [
                "docker", "run", "--rm",
                "-v", f"{_host(pmtiles.parent)}:/in:ro",
                "-v", f"{_host(Path(out))}:/out",
                GDAL_IMAGE,
                "ogr2ogr", "-f", "GeoJSONSeq", "/out/water.geojsonl",
                f"/in/{pmtiles.name}", "water",
                "-oo", f"ZOOM_LEVEL={ZOOM}",
                "-t_srs", "EPSG:4326",
                "-where", "kind <> 'reef'",
                "-select", "kind",
                "-explodecollections",
            ],
            check=True,
        )  # fmt: skip
        lines = (Path(out) / "water.geojsonl").read_text(encoding="utf-8").splitlines()
    shapes = [json.loads(line)["geometry"] for line in lines if line.strip()]
    return [g for g in shapes if g and g["type"] in ("Polygon", "MultiPolygon")]


def build(conn: psycopg.Connection[Any], pmtiles: Path, out: Path) -> int:
    """Write the water file; returns the number of water bodies kept.

    Needs the districts in demo.districts (run seed once first).
    """
    shapes = read_map(pmtiles)
    with conn.transaction():
        conn.execute("create temp table raw_water (geom geometry) on commit drop")
        with conn.cursor() as cur:
            cur.executemany(
                "insert into raw_water values (st_setsrid(st_geomfromgeojson(%s), 4326))",
                [[json.dumps(g)] for g in shapes],
            )
        rows = conn.execute(
            """with water as (
                   select st_union(st_collectionextract(st_makevalid(geom), 3)) as geom
                   from raw_water),
               land as (select st_union(geom) as geom from demo.districts),
               parts as (
                   select (st_dump(st_collectionextract(
                       st_intersection(water.geom, land.geom), 3))).geom as geom
                   from water, land)
               select st_asgeojson(st_simplifypreservetopology(geom, %s), 5)
               from parts
               where st_area(geom::geography) >= %s
               order by st_area(geom::geography) desc""",
            [SIMPLIFY_DEG, MIN_AREA_M2],
        ).fetchall()
    features = [{"type": "Feature", "properties": {}, "geometry": json.loads(r[0])} for r in rows]
    out.parent.mkdir(parents=True, exist_ok=True)
    collection = {
        "type": "FeatureCollection",
        "attribution": ATTRIBUTION,
        "note": "Water inside Sri Lanka's districts, only to keep mock reports on land.",
        "features": features,
    }
    out.write_text(json.dumps(collection, separators=(",", ":")) + "\n", encoding="utf-8")
    return len(features)

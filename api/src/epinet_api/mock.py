"""Mock data for the demo. Every place, person and report here is made up.

Districts are the real 25 (public boundaries). MOH areas are not: each district is cut
into three made-up areas, because real MOH boundaries are not public. Reports, people,
tasks and inspections are random, from a fixed seed, and dated relative to today so the
demo always shows fresh work and some overdue reports. Reports are placed on land: the
district shapes include lagoons and reservoirs, so water (api/mock/water.geojson, made by
`epinet-api water`) is taken out first.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg

CATEGORIES = ("container", "tyre", "drain", "construction", "other")
AREAS_PER_DISTRICT = 3
SEED = 20261226
WATER = Path(__file__).resolve().parents[2] / "mock" / "water.geojson"
SCHOOLS = Path(__file__).resolve().parents[2] / "mock" / "schools.geojson"
SCHOOL_SHARE = 0.2  # of hotspots placed beside a school
SHORE_DEG = 0.0003  # about 30 m: a report moved up to 25 m from its spot stays on land
OPERATIONAL = (
    "demo.inspections, demo.tasks, demo.reports, demo.clusters, demo.uploads, demo.users, "
    "demo.moh_areas, demo.audit_log"
)


@dataclass(frozen=True)
class Seeded:
    users: int
    areas: int
    reports: int
    clusters: int
    samples: list[tuple[str, str]]  # (public reference, private token) to try tracking


def slug(name: str) -> str:
    return name.lower().replace(" ", "-")


def load_districts(conn: psycopg.Connection[Any], geojson: Path) -> int:
    features = json.loads(geojson.read_text(encoding="utf-8"))["features"]
    for f in features:
        conn.execute(
            """insert into demo.districts (code, name_en, geom)
               values (%s, %s, st_multi(st_setsrid(st_geomfromgeojson(%s), 4326)))
               on conflict (code) do update set name_en = excluded.name_en, geom = excluded.geom""",
            [f["properties"]["code"], f["properties"]["name"], json.dumps(f["geometry"])],
        )
    return len(features)


def load_water(conn: psycopg.Connection[Any], water: Path) -> int:
    """Water bodies into a table that lasts until the seed's transaction ends."""
    conn.execute("create temp table mock_water (geom geometry) on commit drop")
    features = json.loads(water.read_text(encoding="utf-8"))["features"]
    with conn.cursor() as cur:
        cur.executemany(
            "insert into mock_water values (st_setsrid(st_geomfromgeojson(%s), 4326))",
            [[json.dumps(f["geometry"])] for f in features],
        )
    conn.execute("create index on mock_water using gist (geom)")
    return len(features)


def make_areas(conn: psycopg.Connection[Any], seed: int) -> int:
    """Three made-up MOH areas per district: Voronoi cells of random points, cut to it."""
    conn.execute(
        """insert into demo.moh_areas (id, district_code, name, geom)
           select code || '-M' || n, code, name_en || ' MOH area ' || n || ' (mock)', geom
           from (
               select d.code, d.name_en,
                      row_number() over (partition by d.code
                          order by st_y(st_centroid(c.cell)) desc) as n,
                      st_multi(st_collectionextract(st_intersection(c.cell, d.geom), 3)) as geom
               from demo.districts d,
               lateral (select (st_dump(st_voronoipolygons(
                            st_generatepoints(d.geom, %s, %s), 0, d.geom))).geom as cell) c
           ) cells
           where not st_isempty(geom)""",
        [AREAS_PER_DISTRICT, seed],
    )
    found = conn.execute("select count(*) from demo.moh_areas").fetchone()
    return int(found[0]) if found else 0


def make_users(conn: psycopg.Connection[Any]) -> dict[str, dict[str, list[str]]]:
    """Staff for every area and district, an admin and three citizens.

    Returns, per MOH area, the ids of its officer and PHIs.
    """

    def add(username: str, name: str, role: str, moh: str | None, district: str | None) -> str:
        row = conn.execute(
            """insert into demo.users (username, display_name, app_role, moh_id, district_code)
               values (%s, %s, %s, %s, %s) returning id""",
            [username, name, role, moh, district],
        ).fetchone()
        assert row is not None
        return str(row[0])

    add("admin", "Demo administrator", "admin", None, None)
    for n in (1, 2, 3):
        add(f"citizen.{n}", f"Demo citizen {n}", "citizen", None, None)
    staff: dict[str, dict[str, list[str]]] = {}
    districts = conn.execute("select code, name_en from demo.districts order by code").fetchall()
    for code, name in districts:
        add(f"rdhs.{slug(name)}", f"Demo RDHS epidemiologist, {name}", "rdhs", None, code)
    areas = conn.execute(
        """select m.id, m.district_code, d.name_en from demo.moh_areas m
           join demo.districts d on d.code = m.district_code order by m.id"""
    ).fetchall()
    for area, code, name in areas:
        n = area.rsplit("-M", 1)[1]
        base = f"{slug(name)}.{n}"
        staff[area] = {
            "officer": [
                add(f"moh.{base}", f"Demo MOH, {name} area {n}", "moh_officer", area, code)
            ],
            "phi": [
                add(
                    f"phi.{base}{letter}",
                    f"Demo PHI {letter.upper()}, {name} area {n}",
                    "phi",
                    area,
                    code,
                )
                for letter in "ab"
            ],
        }
    return staff


def _moved(lng: float, lat: float, metres: float, angle: float) -> tuple[float, float]:
    """A point about this many metres away in this direction (good enough below 1 km)."""
    east, north = metres * math.cos(angle), metres * math.sin(angle)
    return lng + east / (111_320 * math.cos(math.radians(lat))), lat + north / 110_540


def make_reports(
    conn: psycopg.Connection[Any],
    staff: dict[str, dict[str, list[str]]],
    rng: random.Random,
    now: datetime,
) -> tuple[int, list[tuple[str, str]]]:
    """Hotspots in each area; each gets a few reports close together in space and time."""
    citizens = [
        str(r[0])
        for r in conn.execute(
            "select id from demo.users where app_role = 'citizen' order by username"
        )
    ]
    spots = conn.execute(
        """with land as (
               select m.id, st_difference(m.geom, coalesce(
                   (select st_union(st_buffer(w.geom, %s)) from mock_water w
                    where st_intersects(w.geom, m.geom)),
                   st_setsrid('GEOMETRYCOLLECTION EMPTY'::geometry, 4326))) as geom
               from demo.moh_areas m)
           select id, st_x(p), st_y(p) from (
               select id, (st_dump(st_generatepoints(geom, 2, %s))).geom as p from land) s
           order by id""",
        [SHORE_DEG, SEED],
    ).fetchall()
    # Random points are rarely within 200 m of a school, so a share of hotspots is put
    # beside a real one (made-up reports, real school), for the demo to show the flag.
    near_schools: dict[str, list[tuple[float, float]]] = {}
    for area, lng, lat in conn.execute(
        """select m.id, st_x(p), st_y(p) from demo.moh_areas m
           join lateral (select st_transform(s.geom, 4326) as p from demo.schools s
                         where st_covers(m.geom, st_transform(s.geom, 4326))) s on true
           order by m.id, st_x(p), st_y(p)"""
    ):
        near_schools.setdefault(area, []).append((lng, lat))
    count = 0
    samples: list[tuple[str, str]] = []
    for area, lng, lat in spots:
        if rng.random() < 0.3:
            continue  # not every hotspot is active
        if near_schools.get(area) and rng.random() < SCHOOL_SHARE:
            lng, lat = rng.choice(near_schools[area])
            lng, lat = _moved(lng, lat, rng.uniform(40, 150), rng.uniform(0, 2 * math.pi))
        category = rng.choice(CATEGORIES)
        start = now - timedelta(hours=rng.uniform(2, 13 * 24))
        for _ in range(rng.choice((1, 1, 2, 3, 5, 6, 8))):
            at = min(start + timedelta(hours=rng.uniform(0, 72)), now)
            dx, dy = (rng.uniform(-25, 25) for _ in range(2))  # metres
            lng_r, lat_r = _moved(lng, lat, math.hypot(dx, dy), math.atan2(dy, dx))
            token = "tkn_" + secrets.token_urlsafe(16)
            row = conn.execute(
                "select public_ref from demo.record_report("
                "%s, %s, %s, %s, %s, null, null, %s, %s, %s)",
                [
                    category,
                    lng_r,
                    lat_r,
                    hashlib.sha256(token.encode()).digest(),
                    uuid.UUID(int=rng.getrandbits(128)),
                    "Mock report",
                    rng.choice(citizens) if rng.random() < 0.3 else None,
                    at,
                ],
            ).fetchone()
            assert row is not None
            count += 1
            if len(samples) < 3:
                samples.append((str(row[0]), token))
    return count, samples


def make_work(
    conn: psycopg.Connection[Any],
    staff: dict[str, dict[str, list[str]]],
    rng: random.Random,
    now: datetime,
) -> int:
    """Older clusters move on: verified, given to a PHI, inspected. Some stay overdue."""
    clusters = conn.execute(
        """select id, moh_id, first_reported_at, near_school is not null from demo.clusters
           order by first_reported_at"""
    ).fetchall()
    for cluster, area, first, near_school in clusters:
        age = (now - first).total_seconds() / 3600
        draw = rng.random()
        if age < 36 or draw < 0.15:
            continue  # still NEW; the oldest of these are past the 48 h target
        if age < 72 and draw < 0.5:
            conn.execute("update demo.clusters set status = 'VERIFIED' where id = %s", [cluster])
            continue
        tasked = first + timedelta(hours=rng.uniform(20, 46))
        phi = rng.choice(staff[area]["phi"])
        task = conn.execute(
            """insert into demo.tasks
                   (cluster_id, moh_id, assigned_phi, priority, due_at, created_by, created_at)
               values (%s, %s, %s, %s, %s, %s, %s) returning id""",
            [
                cluster,
                area,
                phi,
                "HIGH_NEAR_SCHOOL" if near_school else rng.choice(("ROUTINE", "HIGH")),
                tasked + timedelta(hours=48),
                staff[area]["officer"][0],
                tasked,
            ],
        ).fetchone()
        assert task is not None
        conn.execute("update demo.clusters set status = 'TASKED' where id = %s", [cluster])
        inspected = tasked + timedelta(hours=rng.uniform(4, 60))
        if inspected < now and rng.random() < 0.8:
            wet = rng.randint(1, 9)
            conn.execute(
                """insert into demo.inspections
                       (client_mutation_uuid, task_id, phi_id, inspected_at, larvicide_bti_g,
                        wet_containers, positive_containers, action_notes, received_at)
                   values (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                [
                    uuid.UUID(int=rng.getrandbits(128)),
                    task[0],
                    phi,
                    inspected,
                    rng.choice((0, 25, 50, 100)),
                    wet,
                    rng.randint(0, wet),
                    "Mock inspection",
                    inspected + timedelta(hours=rng.uniform(0, 8)),
                ],
            )
    return len(clusters)


def load_schools(conn: psycopg.Connection[Any], geojson: Path = SCHOOLS) -> int:
    """Real school points (OpenStreetMap, ODbL), kept in metres (EPSG:5234)."""
    features = json.loads(geojson.read_text(encoding="utf-8"))["features"]
    conn.execute("delete from demo.schools")
    with conn.cursor() as cur:
        cur.executemany(
            """insert into demo.schools (osm, name, geom) values
                   (%s, %s, st_transform(st_setsrid(st_makepoint(%s, %s), 4326), 5234))""",
            [
                (
                    f["properties"]["osm"],
                    f["properties"]["name"],
                    *f["geometry"]["coordinates"],
                )
                for f in features
            ],
        )
    return len(features)


def seed(
    conn: psycopg.Connection[Any],
    districts: Path,
    seed: int = SEED,
    water: Path = WATER,
    schools: Path = SCHOOLS,
) -> Seeded:
    """Replace all mock data. Forecasts are kept; districts are refreshed."""
    rng = random.Random(seed)
    now = datetime.now(UTC)
    with conn.transaction():
        conn.execute(f"truncate {OPERATIONAL} restart identity cascade")
        conn.execute("alter sequence demo.report_number restart")
        load_districts(conn, districts)
        load_water(conn, water)
        load_schools(conn, schools)
        areas = make_areas(conn, seed)
        staff = make_users(conn)
        reports, samples = make_reports(conn, staff, rng, now)
        clusters = make_work(conn, staff, rng, now)
        users = conn.execute("select count(*) from demo.users").fetchone()
    return Seeded(int(users[0]) if users else 0, areas, reports, clusters, samples)


def load_drivers(conn: psycopg.Connection[Any], drivers_json: Path) -> int:
    """SHAP parts of the same real forecast (site/drivers.json, made by `epinet drivers`)."""
    content = json.loads(drivers_json.read_text(encoding="utf-8"))
    issued = datetime.fromisoformat(content["issued"])
    rows = [
        (
            d["code"],
            issued,
            step["step"],
            step["expected"],
            d["predicted"],
            json.dumps(d["groups"]),
            d["filled"],
        )
        for step in content["steps"]
        for d in step["districts"]
    ]
    with conn.transaction():
        conn.execute("delete from demo.forecast_drivers where issued = %s", [issued])
        with conn.cursor() as cur:
            cur.executemany(
                """insert into demo.forecast_drivers
                       (district_code, issued, step, expected, predicted, groups, filled)
                   values (%s, %s, %s, %s, %s, %s, %s)""",
                rows,
            )
    return len(rows)


def load_forecasts(conn: psycopg.Connection[Any], site_json: Path) -> int:
    """The real public forecast (site/latest.json): the same numbers as the public site."""
    site = json.loads(site_json.read_text(encoding="utf-8"))
    issued = datetime.fromisoformat(site["issued"])
    rows = [
        (
            d["code"],
            issued,
            f["step"],
            f["week_start"],
            f["week_end"],
            f["cases"],
            f["outbreak_chance"],
            f.get("usual"),
            f.get("ifrc_line"),
            f.get("ifrc_chance"),
        )
        for d in site["districts"]
        for f in d["forecast"]
    ]
    official = [
        (
            d["code"],
            issued,
            o["week_end"],
            o["cases"],
            d.get("ifrc_newest_line") if i == len(d.get("official", [])) - 1 else None,
        )
        for d in site["districts"]
        for i, o in enumerate(d.get("official", []))
    ]
    with conn.transaction():
        conn.execute("delete from demo.forecasts where issued = %s", [issued])
        conn.execute("delete from demo.official_weeks where issued = %s", [issued])
        with conn.cursor() as cur:
            cur.executemany(
                """insert into demo.forecasts (district_code, issued, step, week_start, week_end,
                       cases, outbreak_chance, usual, ifrc_line, ifrc_chance)
                   values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                rows,
            )
            cur.executemany(
                """insert into demo.official_weeks
                       (district_code, issued, week_end, cases, ifrc_line)
                   values (%s, %s, %s, %s, %s)""",
                official,
            )
    return len(rows)

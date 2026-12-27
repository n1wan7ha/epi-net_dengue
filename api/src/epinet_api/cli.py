"""Commands: set up the database, fill it with mock data, and run the API.

Owner commands (migrate, seed, load-forecasts) use DATABASE_URL. The API itself uses
API_DATABASE_URL, the epinet_api role, which can do only what row-level security allows.
"""

from __future__ import annotations

import argparse
import json
import os
from importlib import resources
from pathlib import Path

import psycopg
from psycopg import sql

from epinet_api import mock, registry

REPO = Path(__file__).resolve().parents[3]


def _owner() -> psycopg.Connection[tuple[object, ...]]:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL is not set (see api/.env.example)")
    return psycopg.connect(url)


def migrate(conn: psycopg.Connection[tuple[object, ...]], api_password: str | None) -> list[str]:
    """Apply the SQL files in order, each once. Returns the names applied now."""
    conn.execute(
        "create table if not exists public.epinet_migrations"
        " (name text primary key, applied_at timestamptz not null default now())"
    )
    conn.commit()
    done = {str(r[0]) for r in conn.execute("select name from public.epinet_migrations")}
    applied = []
    folder = resources.files("epinet_api") / "migrations"
    for item in sorted(folder.iterdir(), key=lambda f: f.name):
        if not item.name.endswith(".sql") or item.name in done:
            continue
        with conn.transaction():
            conn.execute(item.read_text(encoding="utf-8").encode())
            conn.execute("insert into public.epinet_migrations (name) values (%s)", [item.name])
        applied.append(item.name)
    if api_password:
        conn.execute(sql.SQL("alter role epinet_api password {}").format(sql.Literal(api_password)))
        conn.commit()
    return applied


def _migrate(args: argparse.Namespace) -> int:
    with _owner() as conn:
        applied = migrate(conn, os.environ.get("API_DB_PASSWORD"))
    print("Applied: " + (", ".join(applied) if applied else "nothing new"))
    return 0


def _seed(args: argparse.Namespace) -> int:
    with _owner() as conn:
        result = mock.seed(conn, args.districts, args.seed, args.water, args.schools)
        registry.load(conn)
    print(
        f"Mock data: {result.areas} MOH areas, {result.users} users, {result.reports} reports"
        f" in {result.clusters} clusters."
    )
    print("Try report tracking with:")
    for ref, token in result.samples:
        print(f"  {ref}  {token}")
    return 0


def _load_forecasts(args: argparse.Namespace) -> int:
    with _owner() as conn:
        rows = mock.load_forecasts(conn, args.path)
        print(f"Loaded {rows} forecast rows from {args.path}")
        # The drivers file beside it, if it explains the same forecast.
        drivers = args.path.with_name("drivers.json")
        if drivers.exists():
            issued = json.loads(args.path.read_text(encoding="utf-8"))["issued"]
            if json.loads(drivers.read_text(encoding="utf-8"))["issued"] == issued:
                print(f"Loaded {mock.load_drivers(conn, drivers)} driver rows from {drivers}")
            else:
                print(f"{drivers} is for another forecast: not loaded")
    return 0


def _load_models(args: argparse.Namespace) -> int:
    with _owner() as conn:
        print(f"Registered {registry.load(conn, args.path)} model versions from {args.path}")
    return 0


def _basemap(args: argparse.Namespace) -> int:
    import json
    import urllib.request

    from epinet_api import basemap

    when = args.build
    if when is None:  # the newest daily build; the date is written into the description
        request = urllib.request.Request(
            "https://build-metadata.protomaps.dev/builds.json",
            headers={"User-Agent": "epinet-api-basemap"},
        )
        with urllib.request.urlopen(request) as r:
            builds = json.load(r)
        when = max(str(b["key"]).removesuffix(".pmtiles") for b in builds)
    info = basemap.build(args.out, when, args.tools, args.max_zoom)
    print(
        f"Offline map: build {info['build']}, zoom 0-{info['max_zoom']},"
        f" {info['bytes'] / 1e6:.1f} MB, sha256 {info['sha256'][:12]}..."
    )
    print(f"Written to {args.out}. Licence: {info['attribution']}")
    return 0


def _water(args: argparse.Namespace) -> int:
    from epinet_api import water

    with _owner() as conn:
        kept = water.build(conn, args.map, args.out)
    print(f"Water: {kept} lakes, lagoons and stretches of sea written to {args.out}.")
    print(f"Licence: {water.ATTRIBUTION}. Run seed again to use it.")
    return 0


def _schools(args: argparse.Namespace) -> int:
    from epinet_api import schools

    found = schools.build(args.out)
    print(f"Schools: {found} written to {args.out}.")
    print(f"Licence: {schools.ATTRIBUTION}. Run seed again to use it.")
    return 0


def _serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("epinet_api.main:create_app", factory=True, host=args.host, port=args.port)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epinet-api", description=__doc__)
    commands = parser.add_subparsers(required=True)

    c = commands.add_parser("migrate", help="create or update the demo tables and rules")
    c.set_defaults(run=_migrate)

    c = commands.add_parser("seed", help="replace all mock data")
    c.add_argument(
        "--districts", type=Path, default=REPO / "web" / "public" / "data" / "districts.geojson"
    )
    c.add_argument("--seed", type=int, default=mock.SEED)
    c.add_argument("--water", type=Path, default=mock.WATER)
    c.add_argument("--schools", type=Path, default=mock.SCHOOLS)
    c.set_defaults(run=_seed)

    c = commands.add_parser("load-forecasts", help="copy a public forecast file into the demo")
    c.add_argument("path", type=Path, help="site/latest.json")
    c.set_defaults(run=_load_forecasts)

    c = commands.add_parser("load-models", help="register the model versions and their scores")
    c.add_argument("path", type=Path, nargs="?", default=registry.FILE)
    c.set_defaults(run=_load_models)

    c = commands.add_parser("basemap", help="make the offline map of Sri Lanka for the phone")
    c.add_argument("--build", help="Protomaps build date YYYYMMDD (default: the newest)")
    c.add_argument("--max-zoom", type=int, default=14)
    c.add_argument("--out", type=Path, default=REPO / "api" / "basemap")
    c.add_argument("--tools", type=Path, default=REPO / "api" / ".tools")
    c.set_defaults(run=_basemap)

    c = commands.add_parser("water", help="make the water file that keeps mock reports on land")
    c.add_argument("--map", type=Path, default=REPO / "api" / "basemap" / "sri-lanka.pmtiles")
    c.add_argument("--out", type=Path, default=mock.WATER)
    c.set_defaults(run=_water)

    c = commands.add_parser("schools", help="fetch the school list for the 200 m flag (OSM)")
    c.add_argument("--out", type=Path, default=mock.SCHOOLS)
    c.set_defaults(run=_schools)

    c = commands.add_parser("serve", help="run the API")
    c.add_argument("--host", default="127.0.0.1")
    c.add_argument("--port", type=int, default=8000)
    c.set_defaults(run=_serve)

    args = parser.parse_args(argv)
    result: int = args.run(args)
    return result


if __name__ == "__main__":
    raise SystemExit(main())

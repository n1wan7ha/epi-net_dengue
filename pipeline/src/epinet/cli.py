"""Command line entry point."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import httpx

from epinet.ingest import ndcu


def _ndcu_archive(args: argparse.Namespace) -> int:
    with httpx.Client(
        headers={"User-Agent": ndcu.USER_AGENT},
        timeout=60,
        follow_redirects=True,
        transport=httpx.HTTPTransport(retries=3),
    ) as client:
        added, failures = ndcu.archive(
            client,
            args.data_dir / "raw" / "ndcu",
            args.data_dir / "manifests" / "ndcu.csv",
            recheck=args.recheck,
        )
    print(f"Archived {len(added)} new file version(s), {len(failures)} failure(s)")
    for failure in failures:
        print(f"  FAILED {failure}")
    return 1 if failures else 0


def _ndcu_status(args: argparse.Namespace) -> int:
    rows = ndcu.read_manifest(args.data_dir / "manifests" / "ndcu.csv")
    for kind, count in sorted(Counter(row.kind for row in rows).items()):
        periods = sorted(row.period_end for row in rows if row.kind == kind and row.period_end)
        span = f", {periods[0]} to {periods[-1]}" if periods else ""
        print(f"{kind}: {count} file(s){span}")
    print("Missing weeks:", [str(day) for day in ndcu.missing_periods(rows, "weekly", 7)])
    print("Missing days:", len(ndcu.missing_periods(rows, "daily", 1)))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="epinet")
    parser.add_argument("--data-dir", type=Path, default=Path("../data"))
    commands = parser.add_subparsers(required=True)

    archive = commands.add_parser("ndcu-archive", help="download new NDCU documents")
    archive.add_argument("--recheck", action="store_true", help="look for silent replacements")
    archive.set_defaults(run=_ndcu_archive)

    status = commands.add_parser("ndcu-status", help="summarise the archive")
    status.set_defaults(run=_ndcu_status)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    result: int = args.run(args)
    return result


if __name__ == "__main__":
    raise SystemExit(main())

"""Command line entry point."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import httpx

from epinet import build_cases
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


def _cases_build(args: argparse.Namespace) -> int:
    tables = build_cases.build(
        args.data_dir / "raw" / "ndcu", args.data_dir / "manifests" / "ndcu.csv"
    )
    out = args.data_dir / "processed"
    build_cases.write_csv(out / "weekly_cases.csv", build_cases.WEEKLY_HEADER, tables.weekly)
    build_cases.write_csv(out / "daily_cumulative.csv", build_cases.DAILY_HEADER, tables.daily)
    build_cases.write_csv(out / "issues.csv", build_cases.ISSUE_HEADER, tables.issues)
    print(f"Read {tables.documents} documents into {out}")
    print(f"Weekly values: {len(tables.weekly)}, daily values: {len(tables.daily)}")
    print(f"Issues for a person to review: {len(tables.issues)}")
    for kind, name, problem, _ in tables.issues:
        print(f"  [{kind}] {name}: {problem}")

    result = build_cases.compare(tables)
    if result.pairs:
        print(f"Daily updates against bulletins, {result.weeks} weeks, {result.pairs} values:")
        print(f"  exact match {result.exact / result.pairs:.1%}")
        print(f"  within 5% or 2 cases {result.within_5_percent_or_2 / result.pairs:.1%}")
        print(f"  total cases {result.daily_total} against {result.bulletin_total}")
        print(f"  daily source is earlier by {result.median_days_earlier:.1f} days (median)")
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

    cases = commands.add_parser("cases-build", help="read reports into checked case tables")
    cases.set_defaults(run=_cases_build)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    result: int = args.run(args)
    return result


if __name__ == "__main__":
    raise SystemExit(main())

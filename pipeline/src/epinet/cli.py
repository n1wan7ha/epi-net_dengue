"""Command line entry point."""

from __future__ import annotations

import argparse
import functools
import os
import shutil
import statistics
import sys
from collections import Counter
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

import httpx

from epinet import build_cases
from epinet.ingest import climate, collect, history, indices, ndcu
from epinet.storage import Bucket

if TYPE_CHECKING:
    from epinet import backtest, vintages
    from epinet.vintages import Floats

BUCKET = "ndcu-raw"


def _site() -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": ndcu.USER_AGENT},
        timeout=60,
        follow_redirects=True,
        transport=httpx.HTTPTransport(retries=3),
    )


def _bucket() -> Bucket:
    try:
        return Bucket(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SECRET_KEY"], BUCKET)
    except KeyError as missing:
        raise SystemExit(f"Set {missing.args[0]} first. See .env.example") from None


def _report(added: int, failures: list[str]) -> int:
    print(f"Archived {added} new file version(s), {len(failures)} failure(s)")
    for failure in failures:
        print(f"  FAILED {failure}")
    return 1 if failures else 0


def _ndcu_archive(args: argparse.Namespace) -> int:
    with _site() as site:
        added, failures = ndcu.archive(
            site,
            args.data_dir / "raw" / "ndcu",
            args.data_dir / "manifests" / "ndcu.csv",
            recheck=args.recheck,
        )
    return _report(len(added), failures)


def _ndcu_collect(args: argparse.Namespace) -> int:
    with _site() as site, _bucket() as bucket:
        age = collect.time_since_success(bucket) if args.skip_hours else None
        if age is not None and age < timedelta(hours=args.skip_hours):
            print(f"Skipped: last collected {age.total_seconds() / 3600:.1f} hours ago")
            return 0
        result = collect.collect(
            site,
            bucket,
            args.data_dir / "raw" / "ndcu",
            args.data_dir / "manifests" / "ndcu.csv",
            recheck=args.recheck,
        )
    for row in result.added:
        print(f"  NEW {row.kind} {row.period_end} {ndcu.file_name(row.url)}")
    print(f"Uploaded {result.uploaded} file(s) to cloud storage")
    return _report(len(result.added), result.failures)


def _ndcu_pull(args: argparse.Namespace) -> int:
    with _bucket() as bucket:
        saved = collect.pull(
            bucket, args.data_dir / "raw" / "ndcu", args.data_dir / "manifests" / "ndcu.csv"
        )
    print(f"Downloaded {saved} file(s) from cloud storage")
    return 0


def _ndcu_fresh(args: argparse.Namespace) -> int:
    with _bucket() as bucket:
        age = collect.time_since_success(bucket)
    if age is None:
        print("No collection has finished successfully yet")
        return 1
    print(f"Last successful collection: {age.total_seconds() / 3600:.1f} hours ago")
    return 1 if age.days >= args.max_days else 0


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
    if delays := build_cases.publication_delays(tables):
        print(
            f"Bulletin delay, {len(delays)} weeks since {build_cases.FIRST_REAL_UPLOAD}: "
            f"median {statistics.median(delays):.1f} days, longest {max(delays):.1f}"
        )
        for days in (7, 8, 14, 15):
            print(f"  published within {days} days: {sum(d <= days for d in delays)}")
    return 0


def _ocr_benchmark(args: argparse.Namespace) -> int:
    from epinet import ocr_benchmark

    results = ocr_benchmark.run(
        args.data_dir / "raw" / "ndcu",
        args.data_dir / "manifests" / "ndcu.csv",
        ocr_benchmark.DAMAGES,
        args.every,
    )
    print("kind    picture           reports read  numbers correct  wrong and not noticed")
    for (kind, damage), scored in results.items():
        scores = [score for _, score in scored]
        cells = sum(score.cells for score in scores)
        read = f"{sum(score.was_read for score in scores)}/{len(scores)}"
        correct = sum(score.correct for score in scores) / cells
        unnoticed = sum(score.unnoticed for score in scores)
        print(f"{kind:7} {damage:17} {read:>12} {correct:>16.2%} {unnoticed:>15} of {cells}")
    return 0


def _hand_check_make(args: argparse.Namespace) -> int:
    from epinet import hand_check

    out = args.data_dir / "hand-check"
    if (out / "sheet.csv").exists() and not args.force:
        raise SystemExit(
            f"{out / 'sheet.csv'} exists and may hold your work. Use --force to replace it"
        )
    cells = hand_check.make(
        args.data_dir / "processed" / "weekly_cases.csv",
        args.data_dir / "manifests" / "ndcu.csv",
        args.data_dir / "raw" / "ndcu",
        out,
    )
    print(f"Wrote {cells} cells to {out / 'sheet.csv'}, with the bulletins beside it")
    return 0


def _hand_check_page(args: argparse.Namespace) -> int:
    from epinet import hand_check_page

    server = hand_check_page.make_server(args.data_dir / "hand-check", args.port)
    print(f"Open http://127.0.0.1:{args.port}/ (Ctrl+C to stop; entries are saved as you type)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
    return 0


def _hand_check_score(args: argparse.Namespace) -> int:
    from epinet import hand_check

    sheet = args.data_dir / "hand-check" / "sheet.csv"
    result = hand_check.score(sheet, args.data_dir / "processed" / "weekly_cases.csv")
    first = sheet.with_name("sheet-first-full-score.csv")
    if result.blank == 0 and not first.exists():
        # Keep the sheet as it was before any second look, so both results can be reported.
        shutil.copyfile(sheet, first)
        print(f"Kept a copy of this first full sheet as {first.name}")
    for d in result.disagreements:
        print(
            f"  #{d.id} {d.file} {d.row}, column {d.column}: "
            f"you {d.you_read!r}, program {d.program_read}"
        )
    print(f"Checked {result.checked} cells ({result.blank} still blank): {result.agree} agree")
    if result.checked:
        print(
            f"Agreement {result.agree / result.checked:.2%}; error rate at most "
            f"{result.error_upper_limit():.2%} (exact one-sided 95% limit)"
        )
    return 1 if result.disagreements else 0


def _indices_build(args: argparse.Namespace) -> int:
    with httpx.Client(timeout=60, follow_redirects=True) as client:
        files = indices.download(client)
    out = args.data_dir / "processed" / "climate_indices.csv"
    build_cases.write_csv(
        out,
        ("index", "month", "value"),
        [(name, month, value) for name, months in files.items() for month, value in months.items()],
    )
    for name, months in files.items():
        print(f"{name}: {len(months)} months, {min(months):%Y-%m} to {max(months):%Y-%m}")
    return 0


def _totals_build(args: argparse.Namespace) -> int:
    """Official monthly totals, beside what the weekly history adds up to."""
    from epinet import totals

    with httpx.Client(timeout=120, follow_redirects=True) as client:
        official = totals.parse(totals.download(client, args.data_dir / "raw" / "monthly"))
    processed = args.data_dir / "processed"
    build_cases.write_csv(
        processed / "official_monthly.csv",
        ("month", "area", "cases", "source"),
        [(month, area, cases, source) for (month, area), (cases, source) in official.items()],
    )
    mine = totals.weekly_by_month(totals.read_history(processed))
    print("year  official   weekly history   share")
    for year in range(2010, 2026):
        months = [m for m, area in official if area == totals.NATIONAL and m.year == year]
        whole = sum(official[m, totals.NATIONAL][0] for m in months)
        ours = sum(mine[m, totals.NATIONAL] for m in months)
        print(f"{year} {whole:9,.0f} {ours:16,.0f} {ours / whole:7.0%}")
    return 0


def _history_test(args: argparse.Namespace) -> int:
    """Does a corrected history give better forecasts in weeks that were reported well?"""
    import numpy as np

    from epinet import backtest, significance, vintages

    delay, step = vintages.Delay.TWO_MISSING, 6
    data = vintages.load(args.data_dir / "processed", delay)
    ending = f"{MAIN_MODEL}-{delay.name.lower()}-development"
    names = {
        "main": f"{ending}.csv",
        "masked": f"{ending}-step6-masked.csv",
        "scaled": f"{ending}-step6-scaled.csv",
    }
    runs = {}
    for name, file in names.items():
        found = significance.read(args.data_dir / "backtest" / file, data)
        runs[name] = found.subset(found.step == step)
    # The rule was written down before the runs: docs/decisions/0010.
    parts = (
        ("March 2024 to 2025 (the test)", "2024-03-01", "2025-12-31"),
        ("2020", "2020-01-01", "2020-12-31"),
    )
    for label, first, last in parts:
        print(f"{label}, two newest weeks missing, step {step}")
        print("history     weeks    WIS    MAE   50%   80%   95%")
        scored = {}
        for name, run in runs.items():
            keep = (run.target_end >= np.datetime64(first)) & (
                run.target_end <= np.datetime64(last)
            )
            part = run.subset(keep)
            scored[name] = part, backtest.truth_rate(data, part)
            s = backtest.summarise(*scored[name])[0]
            cover = "".join(f"{s.coverage[level]:6.0%}" for level in (0.5, 0.8, 0.95))
            print(f"{name:10} {s.weeks:6} {s.wis:6.3f} {s.mae:6.3f}{cover}")
        main, truth = scored["main"]
        tests = [
            significance.compare(name, scored[name][0], main, scored[name][1], truth, step, "wis")
            for name in ("masked", "scaled")
        ]
        for name, result in zip(("masked", "scaled"), significance.holm(tests), strict=True):
            print(f"{name} better than main? Holm p {result.holm_p:.3f}")
        print()

    print("Do the faulty years change the main result? WIS of the main model and two baselines")
    saved = {}
    for name in (MAIN_MODEL, "seasonal-naive", "sarima"):
        file = f"{name}-{delay.name.lower()}-development.csv"
        found = significance.read(args.data_dir / "backtest" / file, data)
        saved[name] = found.subset(found.step == step)
    for label, faulty in (("2021-2023, faulty", True), ("2020, 2024, 2025, complete", False)):
        scores = []
        for run in saved.values():
            years = run.target_end.astype("datetime64[Y]").astype(int) + 1970
            part = run.subset(((years >= 2021) & (years <= 2023)) == faulty)
            scores.append(backtest.summarise(part, backtest.truth_rate(data, part))[0].wis)
        print(
            f"{label:28}" + "".join(f"{n:>16} {w:.2f}" for n, w in zip(saved, scores, strict=True))
        )
    return 0


def _backtest(args: argparse.Namespace) -> int:
    from epinet import backtest, baselines, forest, foundation, models, vintages

    tuned = args.models_dir or args.data_dir / "models"
    tuned_period = "development" if args.period == "rehearsal" else args.period
    choices: dict[str, Callable[[], backtest.Forecaster]] = {
        "persistence": baselines.Persistence,
        "seasonal-naive": baselines.SeasonalNaive,
        "sarima": models.Sarima,
        "negative-binomial": models.NegativeBinomial,
        **{
            f"lightgbm-{leaves}-{rate}": functools.partial(models.LightGbm, leaves, rate)
            for leaves, rate in models.lightgbm_settings()
        },
        **{
            f"forest-{leaf}-{share}": functools.partial(forest.Forest, leaf, share)
            for leaf, share in forest.settings()
        },
        # Ablations of the chosen forest (leaf 5, a third of the inputs).
        "forest-5-third-none": functools.partial(forest.Forest, 5, "third", "none"),
        "forest-5-third-pooled": functools.partial(forest.Forest, 5, "third", "pooled"),
        "forest-5-third-indices": functools.partial(forest.Forest, 5, "third", indices=True),
        "forest-5-third-no-climate": functools.partial(
            forest.Forest, 5, "third", without="climate"
        ),
        "forest-5-third-no-neighbours": functools.partial(
            forest.Forest, 5, "third", without="neighbours"
        ),
        # Sensitivity check: the original target, the rate itself.
        "forest-5-third-rate": functools.partial(forest.Forest, 5, "third", target="rate"),
        "chronos-2": foundation.Chronos2,
        "chronos-2-calibrated": functools.partial(foundation.Chronos2, "district"),
        "timesfm-2.5": foundation.TimesFm25,
        "timesfm-2.5-calibrated": functools.partial(foundation.TimesFm25, "district"),
        "chronos-2-ft": functools.partial(foundation.Chronos2FineTuned, tuned, tuned_period),
        "chronos-2-ft-calibrated": functools.partial(
            foundation.Chronos2FineTuned, tuned, tuned_period, "district"
        ),
    }
    if args.period == "holdout" and not args.no_score:
        raise SystemExit("The hold-out is scored once, and only by `epinet final-test score`.")
    delay = vintages.Delay(args.delay)
    data = _variant_data(args.data_dir / "processed", delay, args.variant)
    first, last = (data.calendar.index(day) for day in _period_weeks(data, args.period))
    # Start early enough that every step reaches the first week of the period.
    model = choices[args.model]()
    warmup = getattr(model, "warmup_weeks", 0)
    # With two weeks missing, step 1 reaches the last week from one issue week later.
    origins = range(first - max(backtest.STEPS) - warmup, last + 2)
    steps = tuple(args.steps) if args.steps else backtest.STEPS

    def progress(done: int, total: int) -> None:
        if done % 10 == 0 or done == total:
            stamp = datetime.now().strftime("%H:%M")
            print(f"progress {done}/{total} issue weeks at {stamp}", file=sys.stderr, flush=True)

    forecasts = backtest.run(model, data, origins, steps, progress)
    keep = backtest.in_period(forecasts, args.period)
    chosen = forecasts.subset(keep)
    name = backtest.file_name(model.name, delay, args.period, steps, args.variant)
    out = args.data_dir / "backtest" / name
    backtest.write(out, chosen, data)
    print(f"{model.name}, {delay}, {args.period}. Forecasts saved in {out}")
    failures = getattr(model, "failures", None)
    if failures is not None:
        print(f"SARIMA fits that failed (seasonal-naive used instead): {failures}")
    if args.no_score:
        return 0
    truth = backtest.truth_rate(data, chosen)
    _print_scores(data, chosen, truth, args.period)
    return 0


def _forecast(args: argparse.Namespace) -> int:
    from epinet import forest, live, vintages

    data = vintages.load(args.data_dir / "processed", vintages.Delay.REAL)
    now = datetime.now(UTC)
    origin = live.latest_origin(data, now)
    for week in live.gaps(args.out_dir, data, origin):
        live.record_missed(args.out_dir, data, week, "not made in time")
        print(f"Missed: {data.calendar.issue_time(week):%Y-%m-%d}")
    issued = data.calendar.issue_time(origin)
    path = live.path_for(args.out_dir, data, origin)
    if args.due:
        return 0 if live.due(args.out_dir, data, origin) else 3
    if path.exists():
        print(f"The forecast issued {issued:%Y-%m-%d} is already in {path}")
        return 0
    if live.too_late(data, origin, now):
        live.record_missed(args.out_dir, data, origin, "first target week already published")
        print(f"Too late for {issued:%Y-%m-%d}: listed as missed")
        return 0
    start = datetime.now()
    forecasts = live.make(forest.Forest(5, "third"), data, origin)
    live.write(path, forecasts, data, now)
    first, last = (
        data.calendar.days(int(w))[1]
        for w in (forecasts.target_week.min(), forecasts.target_week.max())
    )
    minutes = (datetime.now() - start).total_seconds() / 60
    print(f"{live.MODEL} v{live.VERSION}, issued {issued:%Y-%m-%d %H:%M} UTC")
    print(f"Target weeks ending {first} to {last}. Saved in {path} ({minutes:.0f} min)")
    return 0


def _extra_report(args: argparse.Namespace) -> int:
    """The extra results of the plan, section 7, from saved backtest forecasts."""
    import calendar

    import numpy as np

    from epinet import backtest, reporting, significance, vintages

    delay = vintages.Delay(args.delay)
    if delay is vintages.Delay.REAL:
        raise SystemExit("The real-upload case has too few weeks before 2026 to report.")
    data = vintages.load(args.data_dir / "processed", delay)
    step = args.step or (6 if delay is vintages.Delay.TWO_MISSING else 5)
    ending = f"-{delay.name.lower()}-{args.period}.csv"
    paths = sorted((args.data_dir / "backtest").glob(f"*{ending}"))
    names = sorted((p.name.removesuffix(ending) for p in paths), key=lambda n: n != MAIN_MODEL)
    if not names:
        raise SystemExit(f"No saved backtests end in {ending}")
    scale = backtest.mase_scale(data, backtest.PERIODS[args.period][0])
    runs = {}
    for name in names:
        found = significance.read(args.data_dir / "backtest" / f"{name}{ending}", data)
        found = found.subset(found.step == step)
        runs[name] = found, backtest.truth_rate(data, found, open_holdout=_opened(args))

    def scores(name: str, keep: np.ndarray | None = None) -> backtest.Summary:
        found, truth = runs[name]
        if keep is not None:
            found, truth = found.subset(keep), truth[keep]
        return backtest.summarise(found, truth, scale)[0]

    width = max(len(n) for n in names)
    print(f"{args.period}, {delay}, step {step}. Rates per 100,000; width is the mean range width")
    print(f"\n{'model':{width}}   WIS   MAE  MASE   50% width   80% width   95% width")
    for name in names:
        s = scores(name)
        ranges = "".join(f" {s.coverage[v]:5.0%} {s.width[v]:5.1f}" for v in (0.5, 0.8, 0.95))
        print(f"{name:{width}} {s.wis:5.2f} {s.mae:5.2f} {s.mase:5.2f}{ranges}")

    lines = {
        rule: {name: reporting.row_lines(data, runs[name][0], rule) for name in names}
        for rule in reporting.RULES
    }
    for rule in reporting.RULES:
        print(f"\nOutbreaks, {rule}: PR-AUC and Brier score (lower is better)")
        print(f"{'model':{width}}  weeks  share  PR-AUC  Brier")
        for name in names:
            found, truth = runs[name]
            keep = np.ones(len(truth), dtype=bool)
            det = reporting.detection(found, truth, lines[rule][name], rule, keep)
            print(
                f"{name:{width}} {det.rows:6} {det.share:6.1%} {det.pr_auc:7.3f} {det.brier:6.3f}"
            )

    rule = reporting.RULES[0]
    print(f"\nWIS in outbreak and quiet weeks ({rule})")
    print(f"{'model':{width}} outbreak  quiet")
    for name in names:
        label = reporting.outbreak(runs[name][1], lines[rule][name], rule)
        busy, quiet = scores(name, label == 1), scores(name, label == 0)
        print(f"{name:{width}} {busy.wis:8.2f} {quiet.wis:6.2f}")

    if MAIN_MODEL in runs:
        print(f"\nBy target month: {MAIN_MODEL} (well calibrated: about 50%, 10%, 10%)")
        print("month  weeks  median too low  above 90%  below 10%")
        for m in reporting.month_profile(*runs[MAIN_MODEL]):
            name = calendar.month_abbr[m.month]
            print(f"{name:5} {m.rows:6} {m.too_low:15.0%} {m.above_90:10.0%} {m.below_10:10.0%}")

    if args.period == "development":
        print("\nWIS by years (2020-2021 had COVID-19 restrictions)")
        print(f"{'model':{width}} 2020-2021 2022-2025")
        for name in names:
            covid = reporting.in_covid(runs[name][0])
            print(f"{name:{width}} {scores(name, covid).wis:9.2f} {scores(name, ~covid).wis:9.2f}")

    main, other = MAIN_MODEL, "seasonal-naive"
    if main in runs and other in runs:
        found, truth = runs[main]
        print(f"\nBy district: {main} against {other}")
        print(f"{'district':14}   WIS  naive  ratio  MASE   80%  outbreaks  PR-AUC")
        for d, district in enumerate(vintages.DISTRICTS):
            mine = scores(main, found.district == d)
            naive = scores(other, runs[other][0].district == d)
            keep = found.district == d
            o = reporting.detection(found, truth, lines[rule][main], rule, keep)
            print(
                f"{district:14} {mine.wis:5.2f} {naive.wis:6.2f} {mine.wis / naive.wis:6.2f}"
                f" {mine.mase:5.2f} {mine.coverage[0.8]:5.0%} {o.share:10.1%} {o.pr_auc:7.3f}"
            )
    return 0


def _variant_data(processed: Path, delay: vintages.Delay, variant: str | None) -> vintages.Data:
    """The data for one sensitivity check, or the usual data."""
    from epinet import sensitivity, vintages

    if variant == "doubtful":
        return vintages.load(processed, delay, doubtful=True)
    if variant == "rescaled":
        return vintages.load(processed, delay, scale=sensitivity.history_scale(processed))
    if variant == "masked" or variant == "scaled":
        from epinet import totals

        official = totals.read(processed / "official_monthly.csv")
        history = totals.read_history(processed)
        how: totals.Correction = "masked" if variant == "masked" else "scaled"
        adjust = totals.adjustments(history, official, how)
        return vintages.load(processed, delay, adjust=adjust)
    return vintages.load(processed, delay)


def _sensitivity(args: argparse.Namespace) -> int:
    """The three sensitivity checks of the plan, from saved backtests at h = 4."""
    from epinet import backtest, significance, vintages

    delay = vintages.Delay.TWO_MISSING
    step = 6
    folder = args.data_dir / "backtest"
    tail = f"two_missing-{args.period}"
    versions = (
        ("main", None, MAIN_MODEL, f"{tail}.csv"),
        ("doubtful values kept", "doubtful", MAIN_MODEL, f"{tail}-step6-doubtful.csv"),
        ("history rescaled", "rescaled", MAIN_MODEL, f"{tail}-step6-rescaled.csv"),
        ("rate target", None, "forest-5-third-rate", f"{tail}-step6.csv"),
    )
    print(f"{args.period}, {delay}, step {step}. Each version against seasonal-naive on its data")
    print("version                 forest  naive  ratio   80%   95%  DM p (WIS)")
    for label, variant, model, ending in versions:
        main_path = folder / f"{model}-{ending}"
        naive_ending = f"{tail}.csv" if variant is None else ending
        naive_path = folder / f"seasonal-naive-{naive_ending}"
        if not (main_path.exists() and naive_path.exists()):
            print(f"{label:22}  not run yet ({main_path.name}, {naive_path.name})")
            continue
        data = _variant_data(args.data_dir / "processed", delay, variant)
        mine, naive = (significance.read(p, data) for p in (main_path, naive_path))
        mine, naive = mine.subset(mine.step == step), naive.subset(naive.step == step)
        truth_mine, truth_naive = (
            backtest.truth_rate(data, f, open_holdout=_opened(args)) for f in (mine, naive)
        )
        a = backtest.summarise(mine, truth_mine)[0]
        b = backtest.summarise(naive, truth_naive)[0]
        test = significance.compare(label, mine, naive, truth_mine, truth_naive, step, "wis")
        print(
            f"{label:22} {a.wis:6.2f} {b.wis:6.2f} {a.wis / b.wis:6.2f}"
            f" {a.coverage[0.8]:5.0%} {a.coverage[0.95]:5.0%}  {test.p:.2g}"
        )
    return 0


def _site_data(args: argparse.Namespace) -> int:
    """Write the public app's data file from one live forecast file."""
    from epinet import site, vintages

    data = vintages.load(args.data_dir / "processed", vintages.Delay.REAL)
    content = site.build(data, site.read_forecast(args.forecast))
    if found := site.problems(content):
        print("Not saved, so the last good file stays:", *found, sep="\n- ", file=sys.stderr)
        return 1
    site.write(args.out, content)
    print(f"Forecast issued {content['issued']}; saved in {args.out}")
    return 0


def _weather_data(args: argparse.Namespace) -> int:
    """Write recent weekly rain and temperature for the public app."""
    from epinet import site, vintages, weather

    content = weather.build(
        vintages.load_climate(args.data_dir / "processed" / "climate_daily.csv")
    )
    site.write(args.out, content)
    print(f"Weather to {content['week_ends'][-1]}; saved in {args.out}")
    return 0


def _drivers(args: argparse.Namespace) -> int:
    """SHAP parts of one live forecast, by input group, from the same forest."""
    from epinet import drivers, site, vintages

    data = vintages.load(args.data_dir / "processed", vintages.Delay.REAL)
    start = datetime.now()
    content = drivers.build(data, site.read_forecast(args.forecast))
    site.write(args.out, content)
    minutes = (datetime.now() - start).total_seconds() / 60
    print(
        f"Drivers of the forecast issued {content['issued']} (forest fitted"
        f" {content['fitted']}); saved in {args.out} ({minutes:.0f} min)"
    )
    return 0


def _model_registry(args: argparse.Namespace) -> int:
    """Scores for the demo's Champion/Challenger screen, from the saved backtests."""
    from epinet import registry, site, vintages

    data = vintages.load(args.data_dir / "processed", vintages.Delay.TWO_MISSING)
    content = registry.build(data, registry.read(args.data_dir / "backtest", data))
    site.write(args.out, content)
    print(f"Weeks ending {content['first_week_end']} to {content['last_week_end']}, h = 1 to 5")
    print("model                      WIS   80% covered     MAE")
    for v in content["versions"]:
        print(f"{v['id']:22} {v['wis']:7.3f} {v['coverage_80']:13.1%} {v['mae']:7.3f}")
    print(f"Saved in {args.out}")
    return 0


def _public_client() -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": "epinet (+https://github.com/n1wan7ha/epi-net_dengue)"},
        timeout=60,
        follow_redirects=True,
        transport=httpx.HTTPTransport(retries=3),
    )


def _dmc_alerts(args: argparse.Namespace) -> int:
    """Save DMC's recent severe-weather advisories for the public app's banner."""
    import json

    from epinet import site
    from epinet.ingest import dmc

    now = datetime.now(UTC)
    with _public_client() as client:
        items = dmc.fetch(client, now)
    new = dmc.content(items, now)
    old = json.loads(args.out.read_text(encoding="utf-8")) if args.out.exists() else None
    if not dmc.needs_writing(old, new, timedelta(hours=args.refresh_hours)):
        print(f"{len(items)} advisories, unchanged; {args.out} kept")
        return 0
    site.write(args.out, new)
    print(f"{len(items)} advisories in the last 3 days; saved in {args.out}")
    return 0


def _hospitals_build(args: argparse.Namespace) -> int:
    """Fetch hospitals from OpenStreetMap once and save them for the web app."""
    from epinet import site
    from epinet.ingest import hospitals

    with _public_client() as client:
        raw = hospitals.fetch(client)
    content = hospitals.content(raw)
    site.write(args.out, content)
    print(
        f"{len(content['hospitals'])} of {len(raw['elements'])} OpenStreetMap hospitals kept "
        f"(data as of {content['osm_base']}); saved in {args.out}"
    )
    return 0


def _explain(args: argparse.Namespace) -> int:
    """SHAP values for the main model's forecasts in one year."""
    import numpy as np

    from epinet import explain, vintages

    if not 2014 <= args.year <= 2025:
        raise SystemExit("Choose a year from 2014 to 2025; 2026 is the sealed hold-out.")
    data = vintages.load(args.data_dir / "processed", vintages.Delay.TWO_MISSING)
    weeks = [w for w in range(len(data.calendar)) if data.calendar.days(w)[1].year == args.year]
    issues = [data.calendar.issue_time(w) for w in weeks]
    result = explain.explain(data, issues[0], issues, args.step)
    gap = np.abs(result.values.sum(axis=1) + result.expected - result.predicted).max()
    print(
        f"Main model, step {args.step}, forecasts issued in {args.year},"
        f" fitted {issues[0]:%Y-%m-%d}"
    )
    print(
        f"{len(result.predicted)} forecasts; SHAP parts add up to each prediction within {gap:.1e}"
    )
    print(f"Average predicted growth {result.expected:+.3f} (log scale)")
    print("\nMean absolute push on the predicted growth, by group")
    groups = explain.by_group(result)
    total = sum(v for _, v in groups)
    for group, value in groups:
        print(f"  {group:20} {value:.3f}  {value / total:5.1%}")
    print(f"\nTop {args.top} single inputs")
    for name, value in explain.by_input(result)[: args.top]:
        print(f"  {name:26} {value:.3f}")
    return 0


def _print_scores(
    data: vintages.Data, chosen: backtest.Forecasts, truth: Floats, period: str
) -> None:
    from epinet import backtest

    scale = backtest.mase_scale(data, backtest.PERIODS[period][0])
    print("step  weeks     WIS     MAE    RMSE    MASE   50%   80%   95% covered")
    for s in backtest.summarise(chosen, truth, scale):
        cover = "".join(f"{s.coverage[level]:6.0%}" for level in (0.5, 0.8, 0.95))
        print(
            f"{s.step:4} {s.weeks:6} {s.wis:7.2f} {s.mae:7.2f} {s.rmse:7.2f} {s.mase:7.2f}{cover}"
        )


MAIN_MODEL = "forest-5-third"


def _opened(args: argparse.Namespace) -> bool:
    """True only when `final-test score` opened the hold-out; no option sets it."""
    return getattr(args, "holdout_opened", False)


def _ensemble(args: argparse.Namespace) -> int:
    """Build the ensemble from the members' saved backtests and score it."""
    from epinet import backtest, ensemble, significance, vintages

    delay = vintages.Delay(args.delay)
    data = vintages.load(args.data_dir / "processed", delay)
    folder = args.data_dir / "backtest"
    paths = [folder / f"{m}-{delay.name.lower()}-{args.period}.csv" for m in ensemble.MEMBERS]
    missing = [p.name for p in paths if not p.exists()]
    if missing:
        raise SystemExit(f"Run the backtest for these first: {', '.join(missing)}")
    chosen = ensemble.combine([significance.read(p, data) for p in paths])
    out = folder / f"ensemble-{delay.name.lower()}-{args.period}.csv"
    backtest.write(out, chosen, data)
    truth = backtest.truth_rate(data, chosen, open_holdout=_opened(args))
    print(f"ensemble of {', '.join(ensemble.MEMBERS)}, {delay}, {args.period}. Saved in {out}")
    _print_scores(data, chosen, truth, args.period)
    return 0


def _fine_tune_data(args: argparse.Namespace) -> int:
    """Save the series Chronos-2 is fine-tuned on, to take to a GPU machine."""
    from epinet import foundation, vintages

    data = vintages.load(args.data_dir / "processed", vintages.Delay.TWO_MISSING)
    series = {p: foundation.fine_tune_series(data, p) for p in foundation.FINE_TUNE_PERIODS}
    foundation.write_series(args.out, series)
    for period, values in series.items():
        when = foundation.trained_at(data, period)
        print(
            f"{period}: {len(values)} weeks x 25 districts, as known at {when:%Y-%m-%d %H:%M} UTC"
        )
    print(f"Saved in {args.out}")
    return 0


def _fine_tune(args: argparse.Namespace) -> int:
    """Fine-tune Chronos-2 for each period. Needs a GPU (Colab)."""
    from epinet import foundation

    for period, series in foundation.read_series(args.series).items():
        if args.period and period != args.period:
            continue
        out = args.out_dir / foundation.checkpoint_name(period)
        print(f"Fine-tuning for {period} on {len(series)} weeks; saving in {out}", flush=True)
        work = args.out_dir / "work" / period
        foundation.fine_tune(series, out, work, foundation.FINE_TUNE_SPLITS[period])
    return 0


def _significance(args: argparse.Namespace) -> int:
    """The test groups of the plan, section 7, from saved backtest forecasts."""
    from epinet import backtest, significance, vintages

    delay = vintages.Delay(args.delay)
    data = vintages.load(args.data_dir / "processed", delay)
    folder = args.data_dir / "backtest"
    loaded: dict[str, tuple[backtest.Forecasts, Floats] | None] = {}

    def forecasts(model: str) -> tuple[backtest.Forecasts, Floats] | None:
        if model not in loaded:
            path = folder / f"{model}-{delay.name.lower()}-{args.period}.csv"
            if path.exists():
                found = significance.read(path, data)
                truth = backtest.truth_rate(data, found, open_holdout=_opened(args))
                loaded[model] = (found, truth)
            else:
                loaded[model] = None
        return loaded[model]

    losses: tuple[significance.Loss, ...] = ("squared error", "wis")
    if delay is vintages.Delay.REAL:
        raise SystemExit("The real-upload case has too few weeks before 2026 to test.")
    # h counts weeks after the issue week; steps count from the newest published week.
    missing_weeks = 2 if delay is vintages.Delay.TWO_MISSING else 1
    primary = 4 + missing_weeks
    others = tuple(s for s in backtest.STEPS if s != primary)
    climate_steps = tuple(h + missing_weeks for h in (3, 4, 5))
    groups: list[tuple[str, str, list[tuple[str, str, int, significance.Loss]]]] = [
        (
            f"Primary (H1), h = 4 (step {primary})",
            "main better than",
            [
                (MAIN_MODEL, m, primary, loss)
                for m in ("seasonal-naive", "sarima")
                for loss in losses
            ],
        ),
        (
            "Other steps",
            "main better than",
            [
                (MAIN_MODEL, m, step, loss)
                for step in others
                for m in ("seasonal-naive", "sarima")
                for loss in losses
            ],
        ),
        (
            f"Other models, step {primary}",
            "main better than",
            [
                (MAIN_MODEL, m, primary, loss)
                for m in ("persistence", "negative-binomial", "lightgbm-15-0.05")
                for loss in losses
            ],
        ),
        (
            f"Climate (H2), h = 3, 4, 5 (steps {', '.join(map(str, climate_steps))})",
            "with climate better than",
            [
                (MAIN_MODEL, f"{MAIN_MODEL}-no-climate", s, loss)
                for s in climate_steps
                for loss in losses
            ],
        ),
        (
            f"Ocean indices, h = 3, 4, 5 (steps {', '.join(map(str, climate_steps))}), two-sided",
            "differs from",
            [
                (f"{MAIN_MODEL}-indices", MAIN_MODEL, s, loss)
                for s in climate_steps
                for loss in losses
            ],
        ),
        (
            f"Calibration (H4), step {primary}",
            "calibrated better than",
            [(MAIN_MODEL, f"{MAIN_MODEL}-none", primary, "wis")],
        ),
        (
            f"Foundation models, step {primary}, two-sided: do they differ?",
            "differs from",
            [
                (fm, other, primary, loss)
                for fm in (
                    "chronos-2",
                    "chronos-2-calibrated",
                    "chronos-2-ft",
                    "chronos-2-ft-calibrated",
                    "timesfm-2.5",
                    "timesfm-2.5-calibrated",
                )
                for other in (MAIN_MODEL, "seasonal-naive")
                for loss in losses
            ],
        ),
    ]
    groups.append(
        (
            f"Ensemble, step {primary}, two-sided: does it differ from the main model?",
            "differs from",
            [("ensemble", MAIN_MODEL, primary, loss) for loss in losses],
        )
    )
    two_sided_groups = {"differs from"}
    print(f"Diebold-Mariano tests, {delay}, {args.period}. One-sided: is the first model better?")
    print("Losses are averaged over districts each week. Holm correction within each group.")
    print(
        "GW p (Giacomini-White, two-sided) and boot p (block bootstrap) support DM; not corrected."
    )
    for title, verb, tests in groups:
        results, missing = [], set()
        for main, other, step, loss in tests:
            a, b = forecasts(main), forecasts(other)
            if a is None or b is None:
                missing |= {m for m, f in ((main, a), (other, b)) if f is None}
                continue
            label = f"{main} {verb} {other}" if verb in two_sided_groups else f"{verb} {other}"
            results.append(
                significance.compare(
                    label, a[0], b[0], a[1], b[1], step, loss, two_sided=verb in two_sided_groups
                )
            )
        print(f"\n{title}")
        if missing:
            print(f"  not run, no forecasts for: {', '.join(sorted(missing))}")
        if not results:
            continue
        print(f"  {'test':52} {'loss':13} step weeks  better    DM      p   Holm p   GW p boot p")
        for r in significance.holm(results):
            mark = "pass" if r.passed else "-"
            print(
                f"  {r.label:52} {r.loss:13} {r.step:4} {r.weeks:5} {r.better:7.1%} "
                f"{r.statistic:6.2f} {r.p:6.3f} {r.holm_p:7.3f} "
                f"{r.gw_p:6.3f} {r.bootstrap_p:6.3f} {mark}"
            )
    return 0


def _final_test(args: argparse.Namespace) -> int:
    from epinet import final_test

    folder = args.data_dir / "final-test" / args.period
    if args.stage == "forecast":
        return _final_forecasts(args, folder)
    if not (folder / "frozen.json").exists():
        raise SystemExit("Run the forecast stage first.")
    if changed := final_test.changes(folder):
        text = f"Changed since the forecasts were made: {', '.join(changed)}"
        # A rehearsal may repair the scoring code without making the forecasts again.
        if args.period == "holdout" or changed != ["code"]:
            raise SystemExit(text)
        print(f"Note: {text}")
    ready = _final_check(args.period, folder)
    if args.stage == "check":
        return 0 if ready else 1
    if not ready:
        raise SystemExit("Not scored: fix the problems above first.")
    if args.period == "holdout":
        if args.open_holdout != final_test.PHRASE:
            raise SystemExit(
                "Everything is ready. The hold-out is scored once. To do it, add\n"
                f'  --open-holdout "{final_test.PHRASE}"'
            )
        final_test.record_opening(folder, args.again)
    return _final_score(args.period, folder)


def _final_forecasts(args: argparse.Namespace, folder: Path) -> int:
    """Make the forecasts that are not there yet, each in its own process."""
    import subprocess

    from epinet import final_test

    folder.mkdir(parents=True, exist_ok=True)
    final_test.freeze(args.data_dir / "processed", folder, args.period, datetime.now(UTC))
    lanes = {"forests": final_test.FORESTS, "others": final_test.OTHERS}
    runs = lanes[args.lane] if args.lane else final_test.RUNS
    (folder / "logs").mkdir(exist_ok=True)
    failed = []
    for run in runs:
        name = run.file(args.period)
        if (folder / "backtest" / name).exists():
            continue
        start = datetime.now()
        words = run.command(args.period, folder.resolve(), (args.data_dir / "models").resolve())
        with (folder / "logs" / f"{Path(name).stem}.txt").open("w", encoding="utf-8") as log:
            code = subprocess.run(
                [sys.executable, "-m", "epinet.cli", *words], stdout=log, stderr=log
            ).returncode
        minutes = (datetime.now() - start).total_seconds() / 60
        print(f"{'done' if code == 0 else 'FAILED'} {name} ({minutes:.1f} min)", flush=True)
        failed += [name] if code else []
    if failed:
        raise SystemExit(f"{len(failed)} failed; see {folder / 'logs'}")
    return 0


def _final_check(period: str, folder: Path) -> bool:
    from epinet import final_test, significance, vintages

    problems = 0
    data = {d: vintages.load(folder / "processed", d) for d in vintages.Delay}
    for problem in final_test.data_problems(data[vintages.Delay.TWO_MISSING], period):
        print(f"  inputs: {problem}")
        problems += 1
    for run in final_test.RUNS:
        path = folder / "backtest" / run.file(period)
        if not path.exists():
            found = ["not made yet"]
        else:
            saved = significance.read(path, data[run.delay])
            found = final_test.forecast_problems(saved, data[run.delay], run, period)
        for problem in found:
            print(f"  {path.name}: {problem}")
        problems += len(found)
    print(f"{len(final_test.RUNS)} forecast files checked for {period}: {problems} problems")
    return problems == 0


def _final_score(period: str, folder: Path) -> int:
    """Print every result of the plan and keep the text. One failed part does not stop the rest."""
    import contextlib
    import io
    import traceback

    from epinet import vintages

    two, one = str(vintages.Delay.TWO_MISSING), str(vintages.Delay.ONE_MISSING)
    base = {"data_dir": folder, "period": period, "holdout_opened": period == "holdout"}
    parts: list[tuple[str, Callable[[argparse.Namespace], int], dict[str, object]]] = [
        ("Ensemble, two missing", _ensemble, {"delay": two}),
        ("Ensemble, one missing", _ensemble, {"delay": one}),
        ("Tests, two missing (H1 is here)", _significance, {"delay": two}),
        ("Tests, one missing", _significance, {"delay": one}),
        ("Every model and step", _all_scores, {}),
        ("Extra results, two missing", _extra_report, {"delay": two, "step": None}),
        ("Extra results, one missing", _extra_report, {"delay": one, "step": None}),
        ("Sensitivity checks", _sensitivity, {}),
        ("Real upload times", _real_case, {}),
    ]
    failed = []
    results = folder / f"results-{datetime.now():%Y%m%d-%H%M%S}.txt"
    for title, function, extra in parts:
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            try:
                function(argparse.Namespace(**base, **extra))
            except (Exception, SystemExit):
                traceback.print_exc(file=text)
                failed.append(title)
        block = f"\n===== {title} =====\n{text.getvalue()}"
        with results.open("a", encoding="utf-8") as handle:
            handle.write(block)
        print(block)
    print(f"Saved in {results}. Parts that failed: {', '.join(failed) or 'none'}")
    return 1 if failed else 0


def _all_scores(args: argparse.Namespace) -> int:
    """Scores at every step for each saved file of the two assumed delays."""
    from epinet import backtest, significance, vintages

    for delay in (vintages.Delay.TWO_MISSING, vintages.Delay.ONE_MISSING):
        data = vintages.load(args.data_dir / "processed", delay)
        ending = f"-{delay.name.lower()}-{args.period}.csv"
        for path in sorted((args.data_dir / "backtest").glob(f"*{ending}")):
            found = significance.read(path, data)
            truth = backtest.truth_rate(data, found, open_holdout=_opened(args))
            print(f"\n{path.name.removesuffix(ending)}, {delay}")
            _print_scores(data, found, truth, args.period)
    return 0


def _real_case(args: argparse.Namespace) -> int:
    """The third delay case: real upload times, by weeks after the issue week."""
    from epinet import backtest, final_test, significance, vintages

    data = vintages.load(args.data_dir / "processed", vintages.Delay.REAL)
    print("Here the first column is h, weeks after the issue week.")
    for model in (MAIN_MODEL, "seasonal-naive", "sarima"):
        name = backtest.file_name(model, vintages.Delay.REAL, args.period)
        found = significance.read(args.data_dir / "backtest" / name, data)
        if args.period == "holdout":
            found = final_test.real_uploads_only(found, data)
        found = final_test.by_horizon(found)
        truth = backtest.truth_rate(data, found, open_holdout=_opened(args))
        print(f"\n{model}")
        _print_scores(data, found, truth, args.period)
    return 0


def _period_weeks(data: vintages.Data, period: str) -> tuple[date, date]:
    from epinet import backtest

    first, last = backtest.PERIODS[period]
    ends = [data.calendar.days(w)[1] for w in range(len(data.calendar))]
    inside = [end for end in ends if first <= end <= last]
    return inside[0], inside[-1]


def _features_check(args: argparse.Namespace) -> int:
    import numpy as np

    from epinet import features, vintages

    primary_step = 6
    failed = False
    for delay in vintages.Delay:
        data = vintages.load(args.data_dir / "processed", delay)
        weeks = range(len(data.calendar))
        if delay is vintages.Delay.REAL:
            first = data.calendar.index(build_cases.FIRST_REAL_UPLOAD)
            origins = weeks[first:]
        else:
            origins = weeks[max(features.CASE_LAGS) + 2 :]

        leaking = {week: found for week in origins if (found := features.leaks(data, week))}
        failed |= bool(leaking)
        built = features.snapshots(data, origins)
        rows = features.rows_for_step(data, built, primary_step)
        gaps = np.isnan(rows.inputs).mean(axis=0)
        print(f"{delay}: {len(origins)} issue weeks, {len(features.NAMES)} features")
        print(f"  issue weeks with a leak: {len(leaking)}")
        for week, found in list(leaking.items())[:5]:
            print(f"    {data.calendar.days(week)[1]}: {', '.join(found)}")
        print(
            f"  step {primary_step}: {len(rows.target)} rows, "
            f"{int(np.isfinite(rows.target).sum())} with a trusted outcome"
        )
        for name, share in zip(features.NAMES, gaps, strict=True):
            if share:
                print(f"  {name} is missing in {share:.2%} of rows")
        missing = [week - snap.newest_week for week, snap in zip(origins, built, strict=True)]
        for count, times in sorted(Counter(missing).items()):
            print(f"  {count} newest week(s) missing: {times} times")
    return 1 if failed else 0


def _history_build(args: argparse.Namespace) -> int:
    with httpx.Client(timeout=60, follow_redirects=True) as client:
        path = history.download(client, args.data_dir / "raw" / "denguedatahub")
    weeks = history.parse(path.read_text(encoding="utf-8"))
    issues = history.find_issues(weeks)
    doubts = history.find_doubts(weeks)
    out = args.data_dir / "processed"
    build_cases.write_csv(
        out / "history_weekly.csv",
        ("week_start", "week_end", "unit", "cases", "doubt"),
        [
            (w.start, w.end, unit, cases, doubts.get((w.start, unit), ""))
            for w in weeks
            for unit, cases in w.cases.items()
        ],
    )
    build_cases.write_csv(out / "history_issues.csv", ("week_start", "problem"), issues)
    print(f"{len(weeks)} weeks, {weeks[0].start} to {weeks[-1].end}, saved in {out}")
    print(f"Issues for a person to review: {len(issues)}")
    for start, problem in issues:
        print(f"  {start}: {problem}")
    print(f"Values labelled doubtful: {len(doubts)}")
    reasons = Counter((start.year, reason.split(",")[0]) for (start, _), reason in doubts.items())
    for (year, reason), count in sorted(reasons.items()):
        print(f"  {year} {reason}: {count}")

    bulletins = build_cases.latest_weekly(out / "weekly_cases.csv")
    if not bulletins:
        print("Run cases-build first to compare with NDCU bulletins")
        return 0
    print("Compared with NDCU bulletins (history moved by this many weeks):")
    for result in history.compare_lags(weeks, bulletins):
        print(
            f"  {result.year} lag {result.lag_weeks:+d}: {result.pairs} values, "
            f"exact {result.exact / result.pairs:.1%}, difference {result.difference:.1%}, "
            f"correlation {result.correlation:.3f}"
        )
    print("Compared over the same days, without doubtful values:")
    for o in history.compare_same_days(weeks, bulletins, doubts):
        print(
            f"  {o.year}: {o.pairs} values, difference {o.difference:.1%}, "
            f"level {o.level:.3f}, correlation {o.correlation:.3f} "
            f"(bulletins change {o.week_to_week:.1%} from week to week)"
        )
    return 0


def _climate_build(args: argparse.Namespace) -> int:
    project = os.environ.get("EARTHENGINE_PROJECT")
    if not project:
        raise SystemExit("Set EARTHENGINE_PROJECT first. See .env.example")
    raw_dir = args.data_dir / "raw" / "climate"
    newest = climate.download(climate.earth_engine(project), raw_dir, datetime.now(UTC).date())
    rows = list(climate.table(raw_dir))
    out = args.data_dir / "processed" / "climate_daily.csv"
    build_cases.write_csv(out, climate.HEADER, rows)
    print(f"{len(rows)} rows saved in {out}")
    for key, day in newest.items():
        print(f"  {key}: complete from {climate.START} to {day}")
    agreement = climate.rain_agreement(rows)
    lowest = min(agreement, key=lambda name: agreement[name])
    print(
        "Weekly rain, CHIRPS against ERA5-Land: median correlation "
        f"{statistics.median(agreement.values()):.2f}, lowest {agreement[lowest]:.2f} in {lowest}"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="epinet")
    parser.add_argument("--data-dir", type=Path, default=Path("../data"))
    commands = parser.add_subparsers(required=True)

    archive = commands.add_parser("ndcu-archive", help="download new NDCU documents")
    archive.add_argument("--recheck", action="store_true", help="look for silent replacements")
    archive.set_defaults(run=_ndcu_archive)

    collector = commands.add_parser("ndcu-collect", help="archive new documents in the cloud")
    collector.add_argument("--recheck", action="store_true", help="look for silent replacements")
    collector.add_argument(
        "--skip-hours", type=float, default=0, help="do nothing if the last success is newer"
    )
    collector.set_defaults(run=_ndcu_collect)

    puller = commands.add_parser("ndcu-pull", help="copy the cloud archive to this computer")
    puller.set_defaults(run=_ndcu_pull)

    fresh = commands.add_parser("ndcu-fresh", help="fail if collection has stopped")
    fresh.add_argument("--max-days", type=int, default=7)
    fresh.set_defaults(run=_ndcu_fresh)

    status = commands.add_parser("ndcu-status", help="summarise the archive")
    status.set_defaults(run=_ndcu_status)

    cases = commands.add_parser("cases-build", help="read reports into checked case tables")
    cases.set_defaults(run=_cases_build)

    pictures = commands.add_parser("ocr-benchmark", help="test OCR on reports we can already read")
    pictures.add_argument("--every", type=int, default=1, help="use every nth report")
    pictures.set_defaults(run=_ocr_benchmark)

    sample = commands.add_parser(
        "hand-check-make", help="choose bulletin cells for a person to read"
    )
    sample.add_argument("--force", action="store_true", help="replace an existing sheet")
    sample.set_defaults(run=_hand_check_make)

    paper = commands.add_parser(
        "hand-check-page", help="fill the hand-check sheet in a browser, bulletin beside it"
    )
    paper.add_argument("--port", type=int, default=8021)
    paper.set_defaults(run=_hand_check_page)

    scoring = commands.add_parser(
        "hand-check-score", help="compare the filled sheet with the program"
    )
    scoring.set_defaults(run=_hand_check_score)

    rolling = commands.add_parser("backtest", help="score a model by rolling origin")
    rolling.add_argument(
        "--model",
        choices=(
            "persistence",
            "seasonal-naive",
            "sarima",
            "negative-binomial",
            "lightgbm-15-0.05",
            "lightgbm-15-0.1",
            "lightgbm-31-0.05",
            "lightgbm-31-0.1",
            *(f"forest-{leaf}-{share}" for leaf in (5, 10, 20, 40) for share in ("third", "half")),
            "forest-5-third-none",
            "forest-5-third-pooled",
            "forest-5-third-indices",
            "forest-5-third-no-climate",
            "forest-5-third-no-neighbours",
            "forest-5-third-rate",
            "chronos-2",
            "chronos-2-calibrated",
            "timesfm-2.5",
            "timesfm-2.5-calibrated",
            "chronos-2-ft",
            "chronos-2-ft-calibrated",
        ),
        required=True,
    )
    rolling.add_argument(
        "--steps", type=int, nargs="+", choices=range(1, 8), help="Only these steps (default: all)"
    )
    rolling.add_argument(
        "--period", choices=("tuning", "development", "rehearsal", "holdout"), required=True
    )
    rolling.add_argument(
        "--delay",
        choices=("two newest weeks missing", "newest week missing", "real upload times"),
        default="two newest weeks missing",
    )
    rolling.add_argument(
        "--variant",
        choices=("doubtful", "rescaled", "masked", "scaled"),
        help="sensitivity check (doubtful, rescaled) or history experiment (masked, scaled)",
    )
    rolling.add_argument("--no-score", action="store_true", help="only save the forecasts")
    rolling.add_argument("--models-dir", type=Path, help="fine-tuned models (default: data/models)")
    rolling.set_defaults(run=_backtest)

    tune_data = commands.add_parser(
        "chronos-fine-tune-data", help="save the series Chronos-2 is fine-tuned on"
    )
    tune_data.add_argument("--out", type=Path, default=Path("../data/fine-tune/chronos-series.csv"))
    tune_data.set_defaults(run=_fine_tune_data)

    tune = commands.add_parser("chronos-fine-tune", help="fine-tune Chronos-2 (needs a GPU)")
    tune.add_argument("--series", type=Path, required=True)
    tune.add_argument("--out-dir", type=Path, required=True)
    tune.add_argument(
        "--period", choices=("development", "holdout"), help="only this one (default: both)"
    )
    tune.set_defaults(run=_fine_tune)

    live_forecast = commands.add_parser("forecast", help="make this week's live forecast")
    live_forecast.add_argument("--out-dir", type=Path, default=Path("../forecasts"))
    live_forecast.add_argument(
        "--due", action="store_true", help="only check: exit 0 if a forecast is needed, else 3"
    )
    live_forecast.set_defaults(run=_forecast)

    extra = commands.add_parser("report", help="extra results: outbreaks, years, districts")
    extra.add_argument("--period", choices=("tuning", "development"), required=True)
    extra.add_argument(
        "--delay",
        choices=("two newest weeks missing", "newest week missing"),
        default="two newest weeks missing",
    )
    extra.add_argument("--step", type=int, help="default: h = 4 for the delay case")
    extra.set_defaults(run=_extra_report)

    checks = commands.add_parser("sensitivity", help="the plan's sensitivity checks at h = 4")
    checks.add_argument("--period", choices=("tuning", "development"), required=True)
    checks.set_defaults(run=_sensitivity)

    web = commands.add_parser("site-data", help="write the public app's data file")
    web.add_argument("--forecast", type=Path, required=True, help="a live forecast CSV")
    web.add_argument("--out", type=Path, default=Path("../site/latest.json"))
    web.set_defaults(run=_site_data)

    sky = commands.add_parser("weather-data", help="write the public app's rain and temperature")
    sky.add_argument("--out", type=Path, default=Path("../site/weather.json"))
    sky.set_defaults(run=_weather_data)

    drivers = commands.add_parser(
        "drivers", help="what pushed a live forecast up or down (SHAP), for the demo"
    )
    drivers.add_argument("--forecast", type=Path, required=True, help="a live forecast CSV")
    drivers.add_argument("--out", type=Path, default=Path("../site/drivers.json"))
    drivers.set_defaults(run=_drivers)

    versions = commands.add_parser(
        "model-registry", help="scores for the demo's model promotion screen"
    )
    versions.add_argument("--out", type=Path, default=Path("../api/registry/models.json"))
    versions.set_defaults(run=_model_registry)

    alerts = commands.add_parser("dmc-alerts", help="save DMC severe-weather advisories")
    alerts.add_argument("--out", type=Path, default=Path("../site/alerts.json"))
    alerts.add_argument(
        "--refresh-hours", type=float, default=6, help="rewrite unchanged files after this long"
    )
    alerts.set_defaults(run=_dmc_alerts)

    places = commands.add_parser("hospitals-build", help="save hospitals from OpenStreetMap")
    places.add_argument("--out", type=Path, default=Path("../web/public/data/hospitals.json"))
    places.set_defaults(run=_hospitals_build)

    why = commands.add_parser("explain", help="SHAP values: which inputs move the forecasts")
    why.add_argument("--year", type=int, default=2025)
    why.add_argument("--step", type=int, default=6)
    why.add_argument("--top", type=int, default=15)
    why.set_defaults(run=_explain)

    combined = commands.add_parser("ensemble", help="build and score the ensemble")
    combined.add_argument("--period", choices=("tuning", "development"), required=True)
    combined.add_argument(
        "--delay",
        choices=("two newest weeks missing", "newest week missing", "real upload times"),
        default="two newest weeks missing",
    )
    combined.set_defaults(run=_ensemble)

    tests = commands.add_parser("significance", help="Diebold-Mariano tests from the plan")
    # The hold-out is left out on purpose: it is tested once, after everything is frozen.
    tests.add_argument("--period", choices=("tuning", "development"), required=True)
    tests.add_argument(
        "--delay",
        choices=("two newest weeks missing", "newest week missing", "real upload times"),
        default="two newest weeks missing",
    )
    tests.set_defaults(run=_significance)

    final = commands.add_parser("final-test", help="the final test, or its rehearsal on 2025")
    final.add_argument("stage", choices=("forecast", "check", "score"))
    final.add_argument("--period", choices=("rehearsal", "holdout"), default="rehearsal")
    final.add_argument("--lane", choices=("forests", "others"), help="forecast only half the runs")
    final.add_argument("--open-holdout", default="", help=argparse.SUPPRESS)
    final.add_argument("--again", default="", help=argparse.SUPPRESS)
    final.set_defaults(run=_final_test)

    ocean = commands.add_parser("indices-build", help="load El Nino and Indian Ocean indices")
    ocean.set_defaults(run=_indices_build)

    monthly = commands.add_parser(
        "totals-build", help="load official monthly totals and compare them with the history"
    )
    monthly.set_defaults(run=_totals_build)

    corrected = commands.add_parser(
        "history-test", help="score the corrected-history experiment from saved backtests"
    )
    corrected.set_defaults(run=_history_test)

    inputs = commands.add_parser(
        "features-check", help="build model inputs and test them for future data"
    )
    inputs.set_defaults(run=_features_check)

    past = commands.add_parser("history-build", help="load and check the 2006-2026 history")
    past.set_defaults(run=_history_build)

    weather = commands.add_parser("climate-build", help="load daily climate for each district")
    weather.set_defaults(run=_climate_build)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        result: int = args.run(args)
    except httpx.TransportError as error:
        raise SystemExit(f"Network problem: {error}") from None
    return result


if __name__ == "__main__":
    raise SystemExit(main())

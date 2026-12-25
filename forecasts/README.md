# Live forecasts

One file per week, named after its issue day: noon Sri Lanka time on the Tuesday after a week ends. Each file is made by `epinet forecast` and pushed to the `live-forecasts` branch before the bulletin of its first target week appears. The commit time on GitHub shows when it was made. Rules are in section 8 of `docs/analysis-plan.md`.

- `issued`: the issue time (UTC). The forecast uses only what had been published by then.
- `made`: when the file was written.
- `model`, `version`: the model and its version. A change of model gets a new version, scored separately.
- `step`: 1 is the newest week not yet in a bulletin (usually the week that has just ended); 7 is six weeks later.
- `target_week_start`, `target_week_end`: the week forecast.
- `q0.025` to `q0.975`: quantiles of weekly cases per 100,000 people. From `q0.1` to `q0.9` is the 80% range.

A published file is never changed. A week without a forecast is listed in `missed.csv`, with the reason, and is never filled in later.

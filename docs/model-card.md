# Model card: EPI-NET main model, `forest-5-third` version 1

The format follows Mitchell et al. (2019), "Model Cards for Model Reporting". Every number here comes from a command in this repository, named beside it. The 2026 hold-out has not been scored yet: this card shows development results only, and it will be updated once, after the final evaluation.

## What it does

The model forecasts weekly dengue cases per 100,000 people for each of Sri Lanka's 25 districts. Each Tuesday at noon (Sri Lanka time) it gives 7 quantiles (2.5% to 97.5%) for 7 weeks, counted from the newest week in a published bulletin. When the two newest weeks are not yet published, step 6 is 4 weeks after the issue week. That is the primary test.

- **Type:** quantile regression forest (`quantile-forest`), one forest per step, 500 trees, minimum leaf size 5, a third of the inputs tried at each split. Chosen on the tuning period (2014-2019) by mean WIS at step 6 (`epinet backtest --steps 6`).
- **Target:** growth: log(1 + rate) in the target week minus its mean over the newest 4 published weeks. The forecast is that mean plus the predicted growth, turned back into a rate. A forest cannot predict above the values it has seen; growth lets it forecast a level never reached before.
- **Ranges:** split-conformal calibration on the log scale, from the newest 26 finished forecasts per district and step.
- **Refitting:** every 4 weeks, only on outcomes published by the issue time.
- **Code:** `pipeline/src/epinet/forest.py`. Live forecasts: `epinet forecast`, pushed weekly to the `live-forecasts` branch.

## Intended use

- **For:** public awareness and planning: which districts are likely to rise in the coming weeks, with honest ranges.
- **Not for:** individual diagnosis, decisions about one patient, or replacing the National Dengue Control Unit's own surveillance. It forecasts district totals, not where inside a district cases will appear.
- **Users:** the public (Track A web app) and, in a demonstration on mock data only, health staff (Track B).

## Data

| Input | Source | Used as |
|---|---|---|
| Weekly cases, Dec 2006 to Dec 2025 | Weekly Epidemiological Report, via `denguedatahub` | Training and inputs; doubtful values left out of targets and scores |
| Weekly cases from 29 Dec 2025 | NDCU weekly bulletins, read from their PDFs | Inputs and truth |
| Rain, temperature, humidity | ERA5-Land daily (Earth Engine), assumed 10 days late | 12 weekly blocks before the issue day |
| Rain | CHIRPS v3 daily (Earth Engine), assumed 60 days after month end | One 4-week total, 92-119 days before the issue day |
| Population | Census 2024, for every year | Rates and density. Rates for older years are approximate |

51 inputs: own rate at 8 past weeks, neighbours' mean rate at 3, the climate blocks, time of year and population density. Every input uses only what had been published by the issue time (`Data.known_at`), and `epinet features-check` tests this on every issue week.

## Results on development weeks (2020-2025)

`epinet backtest --model forest-5-third --period development`, two newest weeks missing. WIS and MAE are per 100,000 people; lower is better.

| Step | WIS | MAE | MASE | 50% covers | 80% covers | 95% covers |
|---|---|---|---|---|---|---|
| 1 | 0.73 | 1.24 | 0.37 | 52% | 81% | 96% |
| 2 | 0.85 | 1.41 | 0.42 | 52% | 81% | 95% |
| 3 | 0.97 | 1.56 | 0.46 | 53% | 81% | 95% |
| 4 | 1.06 | 1.69 | 0.49 | 53% | 81% | 95% |
| 5 | 1.15 | 1.80 | 0.52 | 53% | 81% | 94% |
| **6** | **1.22** | **1.90** | **0.55** | **54%** | **81%** | **94%** |
| 7 | 1.29 | 1.99 | 0.57 | 54% | 81% | 94% |

At step 6 (`epinet report --period development`, `epinet significance --period development`):

- **Against other models (WIS):** seasonal-naive 2.78, persistence 1.60, SARIMA 1.42, negative binomial 1.38, TimesFM 2.5 1.20, Chronos-2 1.14, LightGBM 1.12, the ensemble 1.14. It beats seasonal-naive, SARIMA and persistence (Holm-corrected Diebold-Mariano), but not LightGBM, Chronos-2 or the ensemble.
- **Outbreak weeks** (above the 75th percentile of past years at the same time of year, and at least 5 cases; 33% of district-weeks): PR-AUC 0.700, Brier score 0.160 (seasonal-naive 0.376 and 0.271).
- **Harder in outbreaks:** WIS 2.25 in outbreak weeks, 0.74 in quiet ones.
- **By district:** better than seasonal-naive in all 25 (WIS ratio 0.28 Galle to 0.80 Ratnapura). Jaffna is the hardest (WIS 3.92).
- **2020-2021 (COVID-19):** WIS 0.98, against 1.34 in 2022-2025.

### By time of year

Overall the ranges are well calibrated, but not in every month. `epinet report --period development --step 6` (and `--step 7`, the farthest week) splits the forecasts by the month the target week ends in. A well-calibrated model has the median below the real count half the time, and the real count above the 80% range (above the 90th percentile) and below it 10% of the time each.

| Target month | Median too low (step 6 / 7) | Above the 80% range (6 / 7) | Below it (6 / 7) |
|---|---|---|---|
| November | 57% / 59% | 12% / 14% | 9% / 8% |
| December | 56% / 55% | 17% / 17% | 9% / 9% |
| January | 61% / 62% | 16% / 19% | 5% / 6% |
| April | 61% / 60% | 16% / 16% | 9% / 8% |
| July | 37% / 36% | 4% / 3% | 12% / 11% |
| All months | 50% / 51% | 10% / 10% | 9% / 8% |

The other months lie between these. So forecasts for December, January and April (the weeks after the two monsoon rises) are too low too often, and forecasts for June to August are a little too high. The public site says this on its "How it works" page.

## What drives it

SHAP values (`epinet explain --year 2025`, and `--year 2019` to check stability) split each step-6 prediction of growth into one part per input. The parts add up to the prediction within 1e-13. Share of the mean absolute push, by group, for the 1,300 forecasts issued in each year:

| Group | 2019 | 2025 |
|---|---|---|
| Own past cases | 33.5% | 24.3% |
| Time of year | 21.7% | 18.2% |
| Humidity (ERA5-Land) | 11.4% | 15.6% |
| Rain 92-119 days before (CHIRPS) | 11.2% | 17.9% |
| Rain (ERA5-Land) | 7.7% | 9.3% |
| Temperature (ERA5-Land) | 6.5% | 7.5% |
| Neighbours' cases | 5.2% | 4.0% |
| Population density | 2.8% | 3.2% |

- The strongest single inputs are the own rate 2 and 3 weeks before the newest week, the time of year, and CHIRPS rain 3-4 months earlier. The forest predicts growth from the mean of the newest 4 weeks, so the older of those weeks tell it the direction of the trend.
- The four climate groups together give 37% (2019) and 50% (2025) of the total, against 39% and 28% for own and neighbours' cases. This fits the ablation: without climate, WIS gets worse, most at the longer steps.
- Time of year, humidity and rain move together with the monsoons, so SHAP splits the credit between them. Their total is the safer reading.

## Checks

- **Ablations** (`epinet backtest`, development, step 6): without climate WIS 1.29 (worse), without neighbours 1.21 (no change), without calibration 1.12 (better: the plan's hypothesis that calibration improves WIS is not supported on development).
- **Sensitivity** (`epinet sensitivity --period development`): with doubtful values kept, with the history rescaled to the bulletin level, or with the original rate target, the forest's WIS stays at 0.44 times seasonal-naive's.

## Limits

- **Development is a rehearsal.** The confirmatory test is the sealed 2026 hold-out, scored once. 2026 was an unusual year, and 52 weeks is a small test.
- **The source changes when the hold-out starts** (WER history to 2025, NDCU bulletins from 2026), so a change in skill cannot be split from a change in data.
- **The history misses cases.** It has 42% of the official total in 2022, 57% in 2021 and 53% to 76% from 2010 to 2016 ([decision 10](decisions/0010-history-misses-cases.md)). Two corrected versions did not give clearly better forecasts. The main model beats seasonal-naive and SARIMA both in the faulty years and in the complete ones.
- **Assumed delays.** Before June 2026 there are no real publication times, so a 2-week delay is assumed throughout.
- **Rare outbreaks are hard to spot.** Where outbreaks are rare (Vavuniya 8%, Mullaitivu 7% of weeks), PR-AUC is low (0.40, 0.44).
- **SHAP is not cause.** It shows what the model uses, not what causes dengue; inputs that move together (season, humidity, rain) share credit.
- **Too low around the year's turn.** Forecasts for November to January and for April were too low more often than the ranges allow (see "By time of year"). A falling forecast for January should be read with that in mind.
- **District totals only.** Nothing finer than a district, and nothing about individuals.

## Ethics

The model uses only published, aggregated counts: no personal data. A forecast can be wrong, so every forecast is shown with its range, and the public pages say what it is not for. Published forecasts are never changed; a missed week is listed, not filled in.

## Versions

| Version | Date | Change |
|---|---|---|
| 1 | 22 Dec 2026 | First live forecast |

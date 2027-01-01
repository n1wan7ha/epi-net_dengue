# What the public site claims, and the proof

Every statement of fact on the public site must point to code, a test or a result in this repository. If one cannot be proven, it is corrected or removed. Commands run in `pipeline/` as `epinet ...`.

**Last checked:** 1 January 2027. **Status:** *Proven* means that code and a test or result support it. *Partly* means that something is assumed or not yet complete, and the site says so.

## The model

| Claim | Code | Test or result | Status |
|---|---|---|---|
| Forecasts for 25 districts | `reference/` (district table), `site.problems` | `test_reference.py`, `test_site.py`: a file without all 25 is not published | Proven |
| 500 trees | `forest.py`, `TREES` | `test_forest.py` | Proven |
| 51 inputs | `features.py` | `test_features.py`; listed in section 5 of the [analysis plan](analysis-plan.md) | Proven |
| Trained again every 4 weeks | `models.py`, `REFIT` | `test_drivers.py`: the live refit date | Proven |
| Counts: Weekly Epidemiological Report to December 2025, then bulletins | `vintages.py` | [Decision 8](decisions/0008-which-source-for-which-period.md) | Proven |
| Weather from ERA5-Land and CHIRPS. No weather forecasts are used | `ingest/climate.py`, `vintages.py` | `test_features.py`: climate appears only after its delay | Proven |
| Population: 2024 census, for every year | `features.py`, `POPULATION` | `test_reference.py` | Proven. The site said "2012 and 2024" until 30 December 2026: the 2012 numbers are stored but never used |
| A new forecast every Tuesday | `live.py`, `scripts/forecast.ps1` | Files of 22 and 29 December 2026 in the [`live-forecasts`](https://github.com/n1wan7ha/epi-net_dengue/tree/live-forecasts/forecasts) branch | Partly: it runs on a laptop, so it can be hours or days late. A missed week is listed, never filled in |

## The tests

| Claim | Code | Test or result | Status |
|---|---|---|---|
| Only what would have been published at each moment is used | `vintages.py`, `Data.known_at` | `test_features.py`: future values are planted, and the check finds them; `test_backtest.py`: models only see the past | Partly: before 31 May 2026 the publication dates are assumed. The site says so |
| Much better than repeating last year's numbers, 2020-2025 | `backtest.py`, `significance.py` | `epinet report --period development --step 6`: WIS 1.22 against 2.78, MAE 1.90 against 4.12. `epinet significance --period development` | Proven for 2020-2025 |
| Some other models did as well or better | The same | The same report: WIS 1.12 (LightGBM), 1.14 (Chronos-2, ensemble), 1.20 (TimesFM), against our 1.22 | Proven |
| The table of errors and ranges | `web/tools/results.py` copies the report | 7,825 forecasts, without doubtful real values. For each week the error is averaged over the districts, then over the weeks | Proven |
| The main model was fixed before any model was scored | [Analysis plan](analysis-plan.md), locked on 23 December 2026 | Git history | Proven |
| 50%, 80% and 95% ranges | `forest.py`: the forest's quantiles, corrected with the newest 26 finished forecasts (split conformal) | At step 6 they held 54%, 81% and 94% of real counts, 2020-2025 | Proven over all weeks. Not in every month, see the next row |
| Too low for November to January and April, a little too high from June to August | `reporting.py`, `month_profile` | `epinet report`, "By target month"; [model card](model-card.md#by-time-of-year) | Proven |
| No 2026 forecast has been scored | `backtest.py` and `final_test.py` refuse without a sentence typed in full | `test_backtest.py`, `test_final_test.py`. Opening writes `opened.json` | Proven for the project's own commands |
| We had seen the 2026 case counts, and one choice was made because of them | [Analysis plan](analysis-plan.md), section 2 and change 4 | - | Stated openly: 2026 is an untouched test, not a blind one |
| Each forecast is public before the bulletin for its weeks | `live.py` refuses late forecasts and never replaces a file | `test_live.py`; commit times on GitHub | Proven. Daily case totals can appear earlier than the bulletin |

## The words on the home page

| Claim | Code | Test or result | Status |
|---|---|---|---|
| "Unusually high week": more cases than in three of four past years at this time, and at least 5 | `reporting.thresholds` | `test_reporting.py` | Proven |
| The chance of it | `reporting.chance_above`, read from the forecast's quantiles | Brier score 0.160 against 0.271 for last year's numbers, 2020-2025 | Proven. It is about the district's count, not about one person |
| Low, moderate, high, very high at 25%, 50% and 75% | `web/src/lib/data.ts`, `band` | `web/tests/forecast.test.ts`: the headline names the level exactly as the scale does | Our own labels, not an official alert |
| "High or very high means the district will probably have more cases than in most past years" | The same: a chance of 50% or more | The same | Proven as what the level means. The forecast itself can be wrong |
| Ampara includes Kalmunai, which official reports count separately | `units.py`, `district_of` | `test_features.py`, `test_history.py`; bulletins have 26 rows | Proven |
| "Why this forecast?" | `explain.py`, `drivers.py` (SHAP) | `test_explain.py`, `test_drivers.py`: the parts add up to the forecast | Proven. It explains the model, not the cause of dengue |
| Dates, next forecast and model version in "About this data" and in the shared message | `web/src/components/AboutData.tsx`, `web/src/lib/share.ts`, read from the forecast file | `web/tests/forecast.test.ts` | Proven |

## Health, warnings and privacy

| Claim | Source or code | Status |
|---|---|---|
| Fever advice and danger signs | World Health Organization, dengue fact sheet; National Dengue Guidelines for adults (2024), pages 14-16 | Partly: a doctor or nurse has not checked our wording yet. The fever page says so |
| Sinhala and Tamil texts | Drafts | Partly: fluent speakers have not checked them yet. Every page says so |
| Weather warnings come from the Disaster Management Centre | `ingest/dmc.py`, checked from GitHub on a schedule | Proven. The site shows the issue time and links the official document. It shows warnings of the last 24 hours, because the documents do not give an end time in a form we can read |
| Hospital list | OpenStreetMap, `ingest/hospitals.py` | Partly: it may be incomplete. The site says so, and shows the date the list was saved |
| No accounts, no cookies, no tracking; location stays on the device | `web/src/lib/mine.ts`, `web/src/lib/district.ts`, `web/src/lib/view.ts` (shared links keep the district after the `#`); the security policy in `web/next.config.ts` allows data only from this site and GitHub | Proven: seen in a browser on 29 December 2026, no cookies and only those two addresses |
| The Android app's "Dengue where I am": the position is never sent or saved, only the district is kept on the phone | `android/dengue/src/main/java/lk/epinet/dengue/Here.kt` and `Area.kt`; `Store.kt` downloads two fixed files and sends nothing about the person | Proven: the saved settings were read on a phone on 31 December 2026 and held a district code, no position. Off until the person turns it on |
| The Android app: free, no account, 1.7 MB, does not update itself, not on Google Play | `android/dengue/`; the release file on GitHub, with its SHA-256 | Proven: that exact file was installed and tried on Android 17 (emulator) on 31 December 2026 |
| Opens without a connection | `web/public/sw.js` | Proven: tested offline on 30 December 2026 |

## Not claimed

The site does not say that a place or a person is safe, that rain or any other input caused a forecast, or that the model is better than every other one.

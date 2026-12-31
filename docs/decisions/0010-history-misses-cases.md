# 10. The weekly history misses cases: an extra experiment

Date: 31 December 2026. Status: finished, no change to the model. The rules below were written and committed before any score. Not part of the analysis plan.

## What we found

`epinet totals-build` adds up the weekly history by month and compares it with official monthly totals.

| Year | Official total | Weekly history | Share |
|---|---|---|---|
| 2010 | 34,188 | 25,135 | 74% |
| 2011 | 28,473 | 21,752 | 76% |
| 2012 | 44,461 | 23,657 | 53% |
| 2013 | 32,063 | 22,514 | 70% |
| 2014 | 47,502 | 35,645 | 75% |
| 2015 | 29,777 | 22,338 | 75% |
| 2016 | 55,150 | 34,662 | 63% |
| 2017 | 186,101 | 175,075 | 94% |
| 2018 | 51,659 | 51,328 | 99% |
| 2019 | 105,049 | 96,008 | 91% |
| 2020 | 31,162 | 30,712 | 99% |
| 2021 | 35,054 | 19,912 | 57% |
| 2022 | 76,689 | 31,867 | 42% |
| 2023 | 88,659 | 74,244 | 84% |
| 2024 | 49,877 | 51,635 | 104% |
| 2025 | 45,563 | 45,093 | 99% |

December 2025 is not included.

- **Cut numbers.** In late 2021 and in 2022 many large numbers seem to have lost their last digit. In 2022 the history has only five district values of 100 or more, in a year with 76,689 cases. In 2021, weeks that should have 130 cases or more are either about right or about one tenth of that.
- **A steady shortfall.** From 2010 to 2016 the history has roughly half to three quarters of the cases. We do not know why. Late reports that were never added to the weekly numbers are one possible reason.
- **2018 to 2020, 2024 and 2025** agree closely.

We have not seen the original weekly reports for these weeks, so "lost its last digit" is our reading of the pattern, not a proven cause.

## Sources of the totals

| Years | Level | Source |
|---|---|---|
| 2010-2020 | District | Epidemiology Unit, collected on Kaggle by `sadaruwan` |
| 2021 | District | NDCU, collected on Kaggle by `hiruranasinghe` |
| 2022 | Country | Ministry of Health, through OpenDengue V1.4 |
| 2023 | Country | WHO, through OpenDengue V1.4 |

The files are downloaded with fixed hashes and are not copied into this repository.

## The experiment

The main model (`forest-5-third`) is run again with two versions of the history. Its settings do not change.

- **Masked.** A week is treated as missing if the country's weeks add up to less than 60% of that month's total, or if a district that should have 100 cases or more has less than a fifth of them.
- **Scaled.** Each week is multiplied by its month's total divided by what the weeks add up to: by district to 2021, by country in 2022 and 2023. Factors stay between 0.5 and 10.

Weeks from 2024 are never changed.

**The test, fixed before the runs:** mean WIS at step 6, two newest weeks missing, for weeks ending from 1 March 2024 to 31 December 2025. The history is complete there, so every version is scored against the same true values. Forecasts for earlier weeks of 2024 were issued before the last totals of 2023 were out, so they are left out. Each version is compared with the main model by the plan's Diebold-Mariano test, with Holm correction over the two. Weeks of 2020 are shown as a second look only: there the scaled version uses totals of the same months, which a real forecast would not have had.

**What follows.** If a version has a lower WIS and a Holm p below 0.05, it becomes a candidate for version 2 of the live forecast, after the final test. Otherwise we report that it did not help. The main model, the locked plan and the 2026 hold-out do not change in either case.

## Result

`epinet history-test`, step 6, 95 weeks from March 2024 to December 2025:

| History | WIS | MAE | 80% range covers | Better than main? (Holm p) |
|---|---|---|---|---|
| Main (unchanged) | 0.868 | 1.359 | 83% | |
| Masked | 0.846 | 1.382 | 81% | 0.181 |
| Scaled | 0.878 | 1.376 | 82% | 0.785 |

**Neither version passes the rule, so the model does not change.** Masking gives a slightly lower WIS but a slightly higher MAE, and the difference could be chance. In 2020, masking changes nothing (1.321 against 1.318) and scaling is worse (1.561).

One likely reason is that the forest predicts growth: if a district loses the same share of its cases every week, most of that cancels out.

**Does the main result depend on the faulty years?** No. WIS at step 6 on development weeks:

| Weeks | Main model | Seasonal-naive | SARIMA |
|---|---|---|---|
| 2021-2023, faulty | 1.25 | 1.87 | 1.31 |
| 2020, 2024 and 2025, complete | 1.18 | 3.68 | 1.53 |

**One fix after the first score.** The first masked run gave no result: a forecast issued in a masked week was empty, and it spoiled the range adjustment of later weeks. Such forecasts are now left out of the adjustment, and the masked version was run again. The scaled result was already known by then. The masking rule, the test weeks and the main model's forecasts did not change.

## Limits

- 2024 and 2025 are development weeks that we have already looked at.
- The country factor for 2022 and 2023 is wrong for single districts: numbers were cut where they were large, mostly in Colombo and Gampaha.
- Development scores for 2021 to 2023, for every model, were measured against these faulty values.

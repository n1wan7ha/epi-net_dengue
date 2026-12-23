# Forecast analysis plan: amendment 1

| | |
|---|---|
| Original plan | `EPI-NET-SAP-2026-10-15`, sent to the project supervisor on 15 October 2026 |
| This amendment | Drafted 17 December 2026 |
| Status | **Locked on 23 December 2026.** Approved by the project owner on 17 December 2026; the supervisor was told and agreed |

The original plan is not replaced. This document lists every change with its reason, then states the full rules that apply. When it is locked, the status line gets the date, and the Git commit is the public record. Any later change becomes a new numbered amendment.

**No forecasting model had been trained or scored on project data when this was drafted.** No forecast result from an earlier report draft is used here.

## 1. What stays the same

- **Places:** 25 districts. Ampara includes Kalmunai, and Colombo includes the city.
- **Primary horizon:** 4 weeks ahead (`h = 4`).
- **Other steps:** gap nowcasts `g = 1, 2` and forecasts `h = 1, 2, 3, 5`.
- **Unit for scoring:** reported suspected cases per 100,000 people, using the 2024 census.
- **Main model:** quantile regression forest with split-conformal calibration.
- **Five baselines:** persistence, 52-week seasonal-naive, SARIMA (1,0,1)(1,1,0)52, negative binomial regression and LightGBM quantiles.
- **Three ablations:** no climate, no neighbour features, no calibration.
- **Main measures:** RMSE, MASE, and the weighted interval score (WIS) over the 50%, 80% and 95% ranges.
- **Significance:** one-sided Diebold-Mariano test with the small-sample correction, against seasonal-naive and SARIMA, with Holm correction at 0.05. The Giacomini-White test and a block bootstrap support it.

## 2. What we had already seen

These facts could have influenced the choices below, so they are stated first.

- National weekly totals for all of 2025 and for 2026 up to week 49, including the peak of about 7,900 cases in week 27 of 2026.
- District values for 2025 and 2026, while checking the readers and comparing sources ([decision 8](decisions/0008-which-source-for-which-period.md)).
- Yearly totals and odd weeks in the 2006-2025 history.

All changes below were made **after** seeing this, and change 4 was made because 2026 was an extreme year. The 2026 hold-out is therefore untouched by any model, but it is not unknown to us. Only the live forecasts (section 8) test weeks that nobody has seen.

## 3. Changes

Changes 1 to 13 are dated 17 December 2026, change 14 is dated 18 December 2026, and change 15 is dated 23 December 2026.

| # | Original | Change | Reason |
|---|---|---|---|
| 1 | NDCU bulletins as the case source | History (`denguedatahub`) for weeks to 26 December 2025, NDCU bulletins from 29 December 2025 | The NDCU site has 2026 bulletins only, which is too short for training |
| 2 | First training window of 104 weeks | Training starts in December 2006, and the first scored week is in January 2014 | In 2007 and 2008 about 40% of district values are zero. A longer start gives steadier models and still leaves 12 years to score |
| 3 | A final 52-week hold-out, dates not fixed | Weeks 1-52 of 2026 (29 December 2025 to 27 December 2026) | Fixes the dates. These weeks come from bulletins, like live use, and no model setting is chosen on them |
| 4 | The forest predicts the case rate | It predicts growth on a log scale, compared with recent weeks, and is converted back. The original version is also reported | A forest cannot predict above the values it has seen, which matters in a year like 2026 |
| 5 | CHIRPS rain, MOD11A1 land temperature, ERA5-Land humidity | ERA5-Land rain, air temperature and humidity, plus CHIRPS v3 rain for older weeks | MOD11A1 ended when the Terra satellite stopped. CHIRPS v2 ends and v3 arrives 1-2 months late |
| 6 | No foundation models | Add Chronos-2 (zero-shot and fine-tuned) and TimesFM 2.5 (zero-shot) as secondary comparisons | New question: do general pretrained models help here? The main model does not change |
| 7 | Newey-West variance with `h - 1` lags (3) | Lags equal to the steps from the newest data minus one (5 for the primary test) | With two missing weeks, `h = 4` is 6 steps ahead, so errors overlap for 5 weeks. Using 3 would make results look too certain |
| 8 | Bootstrap blocks of 4 weeks | Blocks of 8 weeks, with 4 also reported | Same reason as change 7 |
| 9 | A fixed 2-week publication delay | Two cases: two newest weeks missing (**primary**, as in the original) and one missing (secondary) | Since 31 May 2026, 22 of 28 bulletins appeared within 8 days. We keep the harder case as primary so the main test does not become easier |
| 10 | Daily updates not mentioned | Forecasts with and without them, from June 2026 only, reported as exploratory | They arrive about 6 days before the bulletin, but there is too little data for a firm test |
| 11 | Every case value used | 344 of 26,753 history values are treated as missing. Results are repeated with them included | They show mixed-up districts, copied weeks or zeros that look like missing reports |
| 12 | Outbreak: above the 75th percentile of past years for that week | Same, using past weeks within 2 weeks of the same time of year, and at least 5 cases | One week a year gives too few values. Without a minimum, 1 case counts as an outbreak in the quietest districts |
| 13 | Loss for the primary test not stated clearly (absolute error or WIS) | Squared error and WIS | The submitted Contextual Report names RMSE and WIS |
| 14 | No ocean indices | Compare the main model with and without El Nino and Indian Ocean Dipole indices. The main model does not use them | Earlier studies link them to dengue in Sri Lanka over several months. New question, secondary only |
| 15 | No combined forecast | An ensemble: for each quantile, the median across the main model, the better foundation model on development weeks, and seasonal-naive. Secondary only | Combining models is often more reliable than any one of them. Which members to use is fixed on development weeks, never on the hold-out |

## 4. Data rules

- A forecast issued at time T uses only values that were available at T. Automatic tests enforce this.
- Forecasts are issued at **noon on Tuesday** (Sri Lanka time), on the first Tuesday after a week ends.
- **Three delay cases.** The two assumed cases in change 9 apply to every week, including the hold-out, so the primary test is the same task throughout. A third case uses the real upload times, for weeks from 31 May 2026 only, and is secondary. If more than two weeks are missing there, longer steps are trained in the same way.
- **Climate delay:** ERA5-Land is assumed to arrive 10 days after each day. A month of CHIRPS is assumed to arrive 60 days after the month ends. No weather forecasts are used.
- **Ocean index delay:** a month is assumed to arrive 10 days after it ends for El Nino and 150 days for the dipole. Only today's versions of these files exist, so later corrections to old months cannot be removed.
- **Climate is added up in 7-day blocks counted back from the issue day,** not by reporting week. History weeks end on Friday and bulletin weeks on Sunday, so this keeps the climate equally fresh in both.
- **True value for scoring:** the history value up to 2025. From 2026, the value printed in the next week's bulletin, or the first bulletin if that one is missing or fails its check.
- The doubt labels use later weeks. They clean training targets and scores only, and never create a feature.

## 5. Models

- One model per step, from 1 to 7 weeks after the newest published week. The primary test is step 6.
- **Features (51):** log(1 + rate) at 0, 1, 2, 3, 4, 8, 12 and 52 weeks before the newest visible week; the same for the neighbours' mean rate at 0, 1 and 2 weeks; ERA5-Land rain, temperature and humidity in 12 weekly blocks; one 4-week CHIRPS total (92 to 119 days before the issue day, the newest block that is always published); time of year; and population density.
- **Ocean indices (3, for change 14 only):** the newest Nino 3.4 value, the one 3 months before it, and the newest dipole value.
- **Growth target:** log(1 + rate) in the target week minus the mean of log(1 + rate) over the newest 4 visible weeks.
- **Forest:** 500 trees. Minimum leaf size is chosen from 5, 10, 20 and 40, and the share of features from 1/3 and 1/2.
- **LightGBM:** 15 or 31 leaves, and a learning rate of 0.05 or 0.1.
- **Calibration:** the newest 26 finished forecasts per district and step, on the log scale. Forecasts cannot go below zero. Pooling across districts is reported as an extra, because 26 values give a weak 95% range.
- **Refitting:** tree models and regression every 4 weeks. SARIMA settings once a year, with new data added every week. If SARIMA fails to fit, seasonal-naive is used and the number of failures is reported.
- **Ranges for baselines without their own:** persistence and seasonal-naive use the spread of their own past errors.
- **Foundation models** get the same weeks, districts and visible data. If a model does not give a needed quantile (TimesFM 2.5 gives 10% to 90%), its nearest one is used and the same calibration widens it. They are reported with and without calibration.
- **Fine-tuning** Chronos-2 uses weeks to the end of 2019 for the development period and to the end of 2025 for the hold-out.

## 6. Test periods

| Period | Weeks scored | Use |
|---|---|---|
| Tuning | 2014 to 2019 | Choose the settings in section 5 by mean WIS at the primary step. The only period used for choices |
| Development | 2020 to 2025 | Report how all models compare. No choices are made here |
| **Hold-out** | Weeks 1-52 of 2026 | **The confirmatory test. Scored once**, after all code and settings are frozen |
| Live | From February 2027 | Forecasts published before the outcome is known |

**2026 data and live forecasts.** Live models must train and calibrate on 2026 data before the hold-out is scored. The code may do this automatically, but no 2026 score, error or chart of forecasts against real values may be shown until then.

**Pretrained models may have seen old data.** The history is public, so results before their release (September and October 2025) could be too good. The hold-out and live periods are the fair ones.

## 7. Tests

**Primary (hypothesis H1), on the hold-out, step 6:**

1. Average each loss over the 25 districts for each week. Districts move together, so they are not counted as separate evidence.
2. Compare the main model with seasonal-naive and SARIMA, on squared error and on WIS. That is 4 tests, with Holm correction at 0.05.
3. H1 is **supported** only if all 4 pass. Otherwise it is reported as partly supported or not supported, with each result shown.

**Secondary, each group with its own Holm correction:**

- The other 6 steps, and the case with one missing week.
- The main model against persistence, negative binomial and LightGBM.
- Climate ablation at `h = 3, 4, 5` (hypothesis H2).
- The main model with and without ocean indices at `h = 3, 4, 5`.
- Foundation models against the main model and seasonal-naive, two-sided.
- The ensemble against the main model, two-sided.

**Calibration (hypothesis H4):** the 80% range should contain the true value 75% to 85% of the time, and calibration should improve WIS.

**Also reported:** MAE, MASE (target below 1), coverage and width of every range, PR-AUC with the share of outbreak weeks, and Brier score. The second outbreak rule (1.5 times the usual level) is kept. Results are shown separately for outbreak and quiet weeks, for 2020-2021 (COVID-19) and for each district.

**Sensitivity checks:** doubtful values included, history rescaled to the bulletin level, and the original rate target.

## 8. Live forecasts

Each forecast is committed to this public repository before its target week's bulletin appears. A missed week is listed, never filled in later. A model change gets a new version number, and its scores are kept apart.

## 9. Limits

- 52 weeks of one unusual year is a small test. A real improvement may not reach significance, and a result may not hold in a normal year.
- The case source changes exactly when the hold-out starts, so the two effects cannot be separated.
- The assumed delays come from 2026 and may not fit earlier years.

## 10. If the model loses

We report it. All models and all results in this plan are published, including failures. Work that is not in this plan is labelled exploratory.

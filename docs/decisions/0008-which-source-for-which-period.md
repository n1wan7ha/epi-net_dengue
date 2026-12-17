# 8. Which case source to use for which period

Date: 16 December 2026. Status: accepted. No forecasting model had been scored when this was written.

## Context

Three sources give dengue cases by district:

| Source | Covers | Publication times |
|---|---|---|
| History (`denguedatahub`) | December 2006 to 13 September 2026 | None |
| Weekly bulletins (NDCU) | 2026, plus the same weeks of 2025 | Yes, real from June 2026 |
| Daily updates (NDCU) | From 8 June 2026, with gaps | Yes |

Models need the long history for training, but live forecasts will use NDCU documents. [Decision 4](0004-history-is-a-separate-source.md) kept the sources apart until we knew how they relate.

## Evidence

From `epinet history-build` and `epinet cases-build` on 16 December 2026.

**Part of the mismatch was the calendar.** Until 2025 history weeks end on Friday, while bulletin weeks end on Sunday. The comparison now shares each history week evenly over its days and leaves out doubtful values.

| Year | Values | Difference | Level (history / bulletins) | Correlation | Bulletins' own change from week to week |
|---|---|---|---|---|---|
| 2025 | 1,144 | 17.2% | 0.984 | 0.984 | 25.2% |
| 2026 | 857 | 17.0% | 0.968 | 0.980 | 21.7% |

Without this, the 2025 difference was 19.5%. The total level is close, but single district weeks still differ, and we do not know why.

**The history contains values that cannot be right.** 344 of 26,753 (1.3%) are now labelled:

| Problem | Values |
|---|---|
| Districts mixed up, in the weeks ending 5 April, 14 June and 13 September 2026 | 78 |
| Whole week is a copy of the week before (4 weeks) | 104 |
| National total far from nearby weeks (3 weeks) | 78 |
| Zero between clearly busier weeks, probably a missing report | 84 |

In the week ending 14 June 2026, for example, the history gives Colombo 20 cases and Matale 889. The bulletin gives 1,201 and 28. The total check could not see this, because swapping districts does not change the total. The new pattern check finds no such week before 2026.

**Bulletin delay.** For the 28 weeks since 31 May 2026, the median is 6.3 days after the week ends and the longest is 28.3 days.

| Published within | Weeks |
|---|---|
| 7 days | 16 of 28 |
| 8 days | 22 of 28 |
| 14 days | 26 of 28 |

## Decision

1. **Weeks ending up to 26 December 2025: history.** Keep its own week dates. Do not recut weeks to Monday-Sunday, because that would invent daily counts. Add up climate by real dates, not by week number. *(Made exact on 18 December 2026: 7-day blocks counted back from the issue day, see the [analysis plan](../analysis-plan.md).)*
2. **Weeks starting from 29 December 2025: weekly bulletins only.** The 2026 part of the history is used for comparison, never for training or scoring.
3. **The 2025 columns in the bulletins** are used only to measure the difference between sources. They were printed a year later.
4. **Daily updates never replace a bulletin.** They may fill a week whose bulletin is not out yet, labelled as an estimate. Forecasts with and without them are scored separately.
5. **No rescaling.** The history is not multiplied to match the bulletins. A version rescaled by the 2025 ratios is a sensitivity test.
6. **Doubtful values are treated as missing** in training and scoring. The stored numbers stay unchanged ([decision 2](0002-read-but-never-correct.md)). Main results are repeated with these values included.
7. **The true value for scoring a 2026 week** is the one printed in the next week's bulletin, which includes the first revision. If that is missing or fails its check, use the first bulletin.
8. **Assumed delay where no real time exists** (the history, and bulletins before 31 May 2026): score two cases, with one and with two newest weeks missing. These are the report's `g = 1` and `g = 2`.
9. Every row in a combined table carries its source.

## Consequences

- The source changes at the same moment as the year, so a model cannot separate the two effects. Results for 2026 must be reported separately from earlier years.
- The doubt check looks at later weeks. It may clean training targets and scores, but a feature for a forecast must not use a label that was not knowable at that time.
- The history's own publication delay is unknown. The assumption in point 8 comes from 2026 bulletins and may not fit earlier years.
- On a Monday, the newest bulletin was out for 16 of 28 weeks; one day later, 22 of 28. Live forecasts should be issued on Tuesday or later.
- The analysis plan sets the hold-out weeks. It must disclose that these checks looked at district values for 2025 and 2026.

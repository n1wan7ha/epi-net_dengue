# 2. Readers report problems and never correct numbers

Date: 12 December 2026. Status: accepted.

## Context

Official reports sometimes contain mistakes. In the daily update for 24 August 2026, the Ratnapura row repeats Kegalle's number. In the bulletin for week 20, the cumulative 2025 column does not add up to its own printed total.

## Decision

- Every column is added up and compared with the printed total. The result is stored with each value as `ok`, `mismatch` or `unchecked`.
- For the newest week, the total in the opening sentence is compared too.
- A value that fails is kept exactly as printed and listed in `issues.csv` for a person to review.
- A document with a missing row or an unknown layout is rejected as a whole.

## Limits

- Two mistakes that cancel out would pass the sum check.
- Last year's columns show only a week number. We read it as an ISO week, which still needs to be confirmed.

## First result

Reading the archive of 12 December 2026 (49 distinct weekly and 131 distinct daily documents) with `epinet cases-build`:

- The current-week column matched its total in every weekly document.
- 11 weekly documents have other columns that do not add up, 1 has a damaged total row, 1 daily document does not add up, and 1 daily document could not be read.

We also rebuilt weekly counts by subtracting one Sunday's running total from the next:

| Measure | Result |
|---|---|
| Weeks compared | 17 (442 values) |
| Exactly equal to the bulletin | 46.8% |
| Within 5% or 2 cases | 89.6% |
| Total cases | 42,077 against 42,196 |
| Daily source available earlier by | 5.8 days (median) |

Differences are expected, because the source removes duplicates and moves cases between districts after first publication. Daily updates are therefore useful as an early estimate, not as a replacement for the bulletin.

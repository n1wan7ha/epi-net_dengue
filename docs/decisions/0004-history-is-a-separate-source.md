# 4. Keep the long history as a separate source

Date: 13 December 2026. Status: accepted. [Decision 8](0008-which-source-for-which-period.md) adds which source to use for which period, and a better comparison.

## Context

Models need many years of data, but the NDCU site has bulletins for 2026 only. The `denguedatahub` package has weekly cases from December 2006 to September 2026, taken from the Epidemiology Unit's Weekly Epidemiological Reports.

`epinet history-build` checks that history and compares it with NDCU bulletins. Bulletins for 2026 also print the same weeks of 2025, so two years can be compared.

| Result | Value |
|---|---|
| Weeks | 1,029, with none skipped |
| Weeks listed for review | 11 |
| Best match with 2025 bulletins | No shift: difference 19.5%, correlation 0.977 |
| Same, history moved one week | Difference 21.4%, correlation 0.974 |

"Difference" is the sum of absolute differences divided by all bulletin cases. The best match is not clearly better than a one-week shift, so the two sources do not differ by a simple delay. We do not know the exact cause.

## Decision

- Store the history in its own table. Never join it to NDCU numbers without a label.
- Flag odd weeks and do not correct them.
- Download one fixed version and check its hash. The file is GPL-3, so it is not copied into this repository.
- Do not invent publication times. The history has none, so any test that uses it must state the delay it assumes.

## Consequences

- A model trained on the history and used with NDCU bulletins meets a change of source. The evaluation must measure the effect of this.
- The history's calendar changes: weeks run Saturday to Friday until 2025, with a short exception in 2009, and Monday to Sunday in 2026.

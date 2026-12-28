# 7. Check the bulletin reader against a person

Date: 15 December 2026. Status: accepted. Written before any cell was checked.

## Context

The weekly bulletin reader is tested against the totals printed in each bulletin. That check can miss two errors that cancel out, and some printed totals are wrong themselves. The plan's target is at least 99.5% of cells correct on digital PDFs. Only a person reading the PDF can test that.

Reading every cell of 30 bulletins means about 4,700 numbers. A random sample gives the same kind of answer with much less work.

## Decision

**Sample.** `epinet hand-check-make` chooses the cells with a fixed seed (`20261215`), so anyone can repeat the choice:

- The pool is every distinct weekly bulletin file for weeks ending up to 6 December 2026 (week 49). That is 50 files: 49 weeks, plus one week that was replaced. Later bulletins do not change the sample.
- 30 files are drawn, then 20 cells from each file's Table 1 (26 rows by 6 columns). That gives 600 cells.

**Blind reading.** The sheet names each cell by file, row and column, as the bulletin prints them. It does not show what the program read, so the person is not led by it.

**Entry.** Type each value exactly as printed: `1,234`, `12*` when the cell has a star, `Nil` or `-`.

*Added 27 December 2026, before any cell was filled in:* `epinet hand-check-page` shows each bulletin's Table 1 beside its 20 blank cells in a local browser page and saves to the same sheet. The sample, the rules and the scoring are unchanged. The picture is cut at the same fixed place in every file, not where the reader found the table, and the page never loads what the program read. It refuses only entries that are not a number, `Nil` or `-`.

**Scoring.** `epinet hand-check-score` compares the sheet with `weekly_cases.csv`:

- A cell is correct only if both the number and the star match.
- The result is the share of cells that agree, plus an exact (Clopper-Pearson) one-sided 95% upper limit for the error rate.
- The first full score is kept as `sheet-first-full-score.csv`. After that, the person looks at every disagreement again. If the person misread, they fix their entry. If the program misread, it stays an error.
- Both scores are reported: the first one and the one after the second look.
- A reader fix made after the check is reported separately. It does not change this score.

**Target.** The error rate's upper limit is at most 0.5%. With 600 cells this needs 0 errors, which gives an upper limit of 0.498%. One error gives about 0.79%, and the target is then missed. A miss is reported, not explained away.

## Result

Added 28 December 2026. All 600 cells were read by the project owner on 27 and 28 December.

| | Cells that agree | Agreement | Error rate at most (exact one-sided 95% limit) |
|---|---|---|---|
| First score | 598 of 600 | 99.67% | 1.05% |
| After the second look | 600 of 600 | 100% | 0.498% |

The target is met after the second look. The first score alone does not meet it.

The two disagreements were both misreadings by the person, corrected in the second look:

| Cell | First entry | Printed in the bulletin |
|---|---|---|
| Week 9, Kilinochchi, up to week 9 of 2025 | 19 | 17 |
| Week 21, Ratnapura, up to week 21 of 2025 | 232 (the value one column to the left) | 2646 |

The second look was not blind: the scoring command prints the program's value beside each disagreement. Both cells were therefore also compared with a picture of the page, and the printed numbers are the ones above.

## Limits

- It covers Table 1 of the weekly bulletins only. Daily updates are checked against the bulletins instead (see `cases-build`).
- The person checking is the project owner, not an independent reader.
- Only digital PDFs are checked. OCR accuracy is in [0006](0006-ocr-only-when-text-fails.md).

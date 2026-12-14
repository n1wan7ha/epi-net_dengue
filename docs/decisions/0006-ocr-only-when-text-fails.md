# 6. Use OCR only when the PDF text cannot be read

Date: 14 December 2026. Status: accepted.

## Context

One report, the daily update for 31 July 2026, could not be read from its text. Future reports could also arrive as scans.

The letters in that file were correct. Part of the text was turned by an amount too small to see, so the PDF library read it as vertical. Ignoring such tiny turns gives every number exactly, and no other report changed.

## Decision

- Read the digital text first. Use OCR only if that fails, and always list the report for a person to check.
- For OCR, find the table lines, clean each cell, and let Tesseract read it in three shapes. The most common answer wins, because Tesseract can repeat the same mistake at one size (227 as 22).
- Send OCR results through the same readers and total checks as digital text.
- Report digital and OCR accuracy separately.

## Results

From `epinet ocr-benchmark`. Each report with readable text was drawn as a picture, sometimes damaged on purpose, and read by OCR. Numbers in a report that could not be read count as wrong. "Unnoticed" means wrong but not caught by the check against the printed total.

| Picture | Weekly: reports read | Weekly: numbers correct | Daily: reports read | Daily: numbers correct |
|---|---|---|---|---|
| Clean, 300 dpi | 49 of 49 | 100.00% | 130 of 131 | 99.24% |
| 150 dpi | 47 of 49 | 95.92% | 111 of 131 | 84.68% |
| Tilted 1 degree | 49 of 49 | 100.00% | 130 of 131 | 99.24% |
| 1% speckles | 46 of 49 | 93.85% | 130 of 131 | 99.24% |
| 3% speckles | 42 of 49 | 85.64% | 130 of 131 | 99.24% |
| 5% speckles | 41 of 49 | 83.61% | 130 of 131 | 99.24% |
| Heavy blur | 0 of 49 | 0% | 0 of 131 | 0% |

There were no unnoticed mistakes in any row, out of 7,644 weekly and 3,668 daily numbers each. The clean daily report that failed (4 September 2026) has a table joined to the box beside it.

## Limits

- The method was improved on these same reports, so expect lower accuracy on a new layout.
- The damage is artificial. No real scan has been published yet.
- Two mistakes that cancel out would pass the total check.
- Heavy blur is not handled. Such a report is listed as not read.
- The digital text is taken as correct here. A hand check against the printed page is still needed.

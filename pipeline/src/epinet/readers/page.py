"""Open page 1 of a report and take its text."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pdfplumber
from pdfplumber.page import Page

Source = Path | BytesIO


def level(page: Page) -> Page:
    """Undo an invisible turn of the text.

    Some files turn the text by a tiny amount, and pdfplumber then reads it as
    vertical. Text that is really turned is left alone.
    """
    for char in page.chars:
        across, up, sideways, _, _, _ = char["matrix"]
        if abs(up) + abs(sideways) < 0.01 * abs(across):
            char["upright"] = True
    return page


def page_text(source: Source) -> str:
    with pdfplumber.open(source) as pdf:
        return level(pdf.pages[0]).extract_text() or ""

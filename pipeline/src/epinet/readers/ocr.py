"""Read a report from its picture, for PDFs whose text cannot be used.

Tesseract reads badly when a page has table lines and coloured cells. So we find
the table lines first, cut out each cell, turn it into black on white, and give
Tesseract two clean lists: one of names, one of numbers. The result is text in
the same layout as a digital PDF, so the normal readers and their checks apply.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from difflib import get_close_matches
from pathlib import Path

import cv2
import numpy as np
import pdfplumber
from cv2.typing import MatLike
from numpy.typing import NDArray

from epinet.readers.page import Source
from epinet.units import DAILY_UNITS, WEEKLY_UNITS

Image = MatLike

DPI = 300
DRAWING = threading.Lock()  # pdfium crashes when two threads draw
_LINE = 100  # shortest run of pixels that counts as a table line
_CELL_HEIGHT = 48  # height of the text area of each cell given to Tesseract
# Tesseract can misread the same text every time: 227 as 22, or a narrow 754 as 154.
# So each cell is read in three shapes, given as height and extra width.
_SHAPES = ((48, 1.0), (40, 1.3), (32, 1.6))
_GAP = 40
_NAMES = sorted({*DAILY_UNITS, *WEEKLY_UNITS, "Nuwaraeliya", "Total"})
_WINDOWS_PATH = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")


@dataclass(frozen=True)
class Table:
    """Pixel positions of the lines between rows and between columns."""

    rows: tuple[int, ...]
    columns: tuple[int, ...]


def render(source: Source) -> Image:
    """Draw page 1 as a picture."""
    with DRAWING, pdfplumber.open(source) as pdf:
        drawn = pdf.pages[0].to_image(resolution=DPI).original.convert("RGB")
    return cv2.cvtColor(np.asarray(drawn, dtype=np.uint8), cv2.COLOR_RGB2BGR)


def _tesseract(image: Image, *options: str) -> str:
    program = os.environ.get("TESSERACT") or shutil.which("tesseract") or str(_WINDOWS_PATH)
    _, png = cv2.imencode(".png", image)
    command = [program, "-", "-", "--dpi", str(DPI), "-l", "eng", *options]
    try:
        done = subprocess.run(command, input=png.tobytes(), capture_output=True, check=True)
    except FileNotFoundError:
        raise RuntimeError("Tesseract is not installed, or set TESSERACT to its path") from None
    return done.stdout.decode("utf-8")


def _centres(strength: NDArray[np.float64], least: float, apart: int) -> tuple[int, ...]:
    """Middle of each strong run. Of two lines too close together, keep the stronger."""
    on = np.concatenate(([0], (strength >= least).astype(np.int8), [0]))
    edges = np.flatnonzero(np.diff(on))
    runs = [(float(strength[a:b].max()), int(a + b) // 2) for a, b in edges.reshape(-1, 2)]
    kept: list[int] = []
    for _, middle in sorted(runs, reverse=True):
        if all(abs(middle - other) >= apart for other in kept):
            kept.append(middle)
    return tuple(sorted(kept))


def _remove_speckles(image: Image) -> Image:
    """Clean a page only if it has many single wrong pixels, as filters also harm thin digits."""
    smooth = cv2.medianBlur(image, 3)
    if (cv2.absdiff(image, smooth).max(axis=2) > 100).mean() < 0.005:
        return image
    return np.asarray(cv2.medianBlur(smooth, 3), dtype=np.uint8)


def _straighten(image: Image) -> Image:
    """Turn the page so that its long, nearly level lines become level."""
    small = cv2.resize(image, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)  # for speed
    edges = cv2.Canny(small, 50, 150)
    least = small.shape[1] // 6
    lines = cv2.HoughLinesP(edges, 1, np.pi / 1800, 200, minLineLength=least, maxLineGap=5)
    if lines is None:
        return image
    x1, y1, x2, y2 = lines.reshape(-1, 4).T.astype(np.float64)
    angles = np.degrees(np.arctan2(y2 - y1, x2 - x1))
    level = angles[np.abs(angles) < 5]
    if len(level) == 0 or abs(angle := float(np.median(level))) < 0.1:
        return image
    height, width = image.shape[:2]
    turn = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
    turned = cv2.warpAffine(
        image, turn, (width, height), flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255)
    )
    return np.asarray(turned, dtype=np.uint8)


def find_tables(image: Image) -> list[Table]:
    # A pale blue line beside a red cell only shows in the red channel, so use all three
    ink = np.zeros(image.shape[:2], np.uint8)
    for channel in cv2.split(image):
        ink |= cv2.adaptiveThreshold(
            255 - channel, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 31, -10
        )
    across = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((1, _LINE), np.uint8))
    down = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((_LINE, 1), np.uint8))
    # Thicken lines very little here, so that tables side by side do not join
    joined = cv2.dilate(cv2.bitwise_or(across, down), np.ones((3, 3), np.uint8))
    _, _, boxes, _ = cv2.connectedComponentsWithStats(joined)
    thick = np.ones((7, 7), np.uint8)
    across, down = cv2.dilate(across, thick), cv2.dilate(down, thick)
    tables = []
    for x, y, width, height, _ in boxes[1:]:
        if width < 4 * _LINE or height < 4 * _LINE:
            continue
        box = np.s_[y : y + height, x : x + width]
        rows = _centres((across[box] > 0).mean(axis=1), 0.6, 25)
        columns = _centres((down[box] > 0).mean(axis=0), 0.3, 80)  # red cells hide some lines
        if len(rows) > 5 and len(columns) > 2:
            tables.append(
                Table(tuple(int(y) + r for r in rows), tuple(int(x) + c for c in columns))
            )
    return sorted(tables, key=lambda table: table.columns[0])


def _clean(cell: Image) -> Image | None:
    """Turn any colour scheme into black text on white. None if the cell is empty."""
    flat = cell.max(axis=2)  # red fill and red stars become white, black stays black
    if np.percentile(flat, 95) - np.percentile(flat, 1) < 40:
        flat = cv2.cvtColor(cell, cv2.COLOR_BGR2GRAY)
    flat = cv2.resize(flat, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    _, black = cv2.threshold(flat, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    if (black == 0).mean() > 0.5:
        black = 255 - black
    ink = np.argwhere(black == 0)
    if len(ink) < 20:
        return None
    (top, left), (bottom, right) = ink.min(axis=0), ink.max(axis=0) + 1
    text = black[top:bottom, left:right]
    scale = _CELL_HEIGHT / max(bottom - top, 1)
    return cv2.resize(text, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)


def _has_red_star(cell: Image) -> bool:
    """The source marks revised values with a small red star beside black digits."""
    blue, green, red = (cell[:, :, i].astype(np.int16) for i in range(3))
    share = float((red - np.maximum(blue, green) > 150).mean())
    has_black = bool((cell.max(axis=2) < 110).mean() > 0.005)
    return has_black and 0.002 < share < 0.2  # more than this is a red cell, not a star


def _read_list(cells: Sequence[Image], allowed: str, height: int, stretch: float) -> list[str]:
    """Read many one-line cells in one call, stacked from top to bottom."""
    if not cells:
        return []
    scale = height / _CELL_HEIGHT
    cells = [
        cv2.resize(cell, None, fx=scale * stretch, fy=scale, interpolation=cv2.INTER_AREA)
        for cell in cells
    ]
    step = height + _GAP
    sheet = np.full((step * len(cells) + _GAP, max(c.shape[1] for c in cells) + 80), 255, np.uint8)
    for index, cell in enumerate(cells):
        top = _GAP + index * step
        sheet[top : top + cell.shape[0], 40 : 40 + cell.shape[1]] = cell
    options = ["-c", f"tessedit_char_whitelist={allowed}"] if allowed else []
    found = [""] * len(cells)
    for line in _tesseract(sheet, "--psm", "6", *options, "tsv").splitlines()[1:]:
        part = line.split("\t")
        if part[0] == "5" and part[11].strip():
            middle = int(part[7]) + int(part[9]) / 2
            index = min(int((middle - _GAP / 2) // step), len(cells) - 1)
            found[index] = f"{found[index]} {part[11]}".strip()
    return found


def _name(text: str) -> str:
    close = get_close_matches(text.strip("*. "), _NAMES, n=1, cutoff=0.8)
    return close[0] if close else text


def _number(text: str) -> str:
    """Only N, digits and a few signs are allowed, so "Nil" always contains an N."""
    text = text.replace(" ", "")
    return "Nil" if "N" in text else text or "?"


def _read(cells: Sequence[Image], tidy: Callable[[str], str], allowed: str = "") -> list[str]:
    """Read every cell in three shapes and keep the most common answer."""
    readings = [_read_list(cells, allowed, height, stretch) for height, stretch in _SHAPES]
    return [
        Counter(tidy(text) for text in same_cell).most_common(1)[0][0]
        for same_cell in zip(*readings, strict=True)
    ]


def read_rows(image: Image, tables: Sequence[Table]) -> list[list[str]]:
    """Return the rows of every table. The first cell is a name, the rest are numbers."""
    names: list[tuple[int, int]] = []
    numbers: list[tuple[int, int]] = []
    stars: list[str] = []
    name_cells: list[Image] = []
    number_cells: list[Image] = []
    rows: list[list[str]] = []
    for table in tables:
        for top, bottom in zip(table.rows, table.rows[1:], strict=False):
            rows.append([""] * (len(table.columns) - 1))
            edges = zip(table.columns, table.columns[1:], strict=False)
            for column, (left, right) in enumerate(edges):
                crop = image[top + 7 : bottom - 6, left + 4 : right - 6]
                cell = _clean(crop) if min(crop.shape[:2]) > 10 else None
                if cell is None:
                    continue
                if column == 0:
                    names.append((len(rows) - 1, column))
                    name_cells.append(cell)
                else:
                    numbers.append((len(rows) - 1, column))
                    number_cells.append(cell)
                    stars.append("*" if _has_red_star(crop) else "")
    for (row, column), text in zip(names, _read(name_cells, _name), strict=True):
        rows[row][column] = text
    found = _read(number_cells, _number, "0123456789N.%,")
    for (row, column), text, star in zip(numbers, found, stars, strict=True):
        if len(rows[row]) > 3:  # only the daily tables, with three columns, have percentages
            star = "*" if text.endswith("%") else star  # a black star read as a percent sign
            text = text.rstrip("%")
        rows[row][column] = text + star
    return rows


def page_text(image: Image) -> str:
    """Return the headings and the tables as text, one table row per line."""
    image = _straighten(_remove_speckles(image))
    tables = find_tables(image)
    rest = image.min(axis=2)
    for table in tables:
        rest[table.rows[0] : table.rows[-1], table.columns[0] : table.columns[-1]] = 255
    heading = _tesseract(rest[: image.shape[0] // 3], "--psm", "11")
    return "\n".join([heading, *(" ".join(row) for row in read_rows(image, tables))])

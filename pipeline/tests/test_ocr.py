import os
import shutil
from datetime import date
from pathlib import Path

import cv2
import numpy as np
import pytest

from epinet import build_cases, ocr_benchmark
from epinet.ingest import ndcu
from epinet.readers import Check, ocr
from epinet.readers.daily import read_daily
from epinet.readers.page import page_text
from epinet.units import DAILY_UNITS

RED, BLACK, WHITE = (0, 0, 255), (0, 0, 0), (255, 255, 255)
HAS_TESSERACT = bool(
    os.environ.get("TESSERACT") or shutil.which("tesseract") or ocr._WINDOWS_PATH.exists()
)
needs_tesseract = pytest.mark.skipif(not HAS_TESSERACT, reason="Tesseract is not installed")


def write(image: ocr.Image, text: str, x: int, y: int) -> None:
    cv2.putText(image, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 1.2, BLACK, 3, cv2.LINE_AA)


def draw_table(image: ocr.Image, rows: list[list[str]], x: int, y: int, widths: list[int]) -> None:
    edges = [x, *(x + int(total) for total in np.cumsum(widths))]
    for index, row in enumerate(rows):
        top = y + index * 60
        for text, left, right in zip(row, edges, edges[1:], strict=False):
            cv2.rectangle(image, (left, top), (right, top + 60), BLACK, 3)
            write(image, text, left + 20, top + 43)


def daily_page() -> ocr.Image:
    """A made-up daily update: every unit has 250 cases, 7,000 in total."""
    image = np.full((2250, 2600, 3), 255, np.uint8)
    write(image, "Current Status of Dengue in Sri Lanka", 60, 90)
    write(image, "As of 11.12.2026 midnight", 1300, 90)
    names = ("July", "June", "May", "April", "March", "February", "January")
    months = [["2026", "7000"], *([name, "1000"] for name in names)]
    draw_table(image, months, 40, 200, [300, 250])
    rows = [[unit, "250", "3.57%"] for unit in DAILY_UNITS]
    draw_table(image, rows[:14], 700, 200, [420, 220, 220])
    draw_table(image, rows[14:], 1650, 200, [420, 220, 220])
    return image


def test_finds_tables_and_their_lines() -> None:
    tables = ocr.find_tables(daily_page())
    assert [(len(t.rows), len(t.columns)) for t in tables] == [(9, 3), (15, 4), (15, 4)]
    assert tables[0].rows[0] == pytest.approx(200, abs=3)
    assert tables[0].columns == pytest.approx((40, 340, 590), abs=3)


def test_star_is_red_beside_black_digits() -> None:
    cell = np.full((50, 120, 3), 255, np.uint8)
    cell[10:40, 10:20] = BLACK
    assert not ocr._has_red_star(cell)
    cell[10:20, 90:100] = RED
    assert ocr._has_red_star(cell)
    only_red = np.full((50, 120, 3), 255, np.uint8)
    only_red[10:40, 10:20] = RED
    assert not ocr._has_red_star(only_red)


def test_names_and_numbers_are_tidied() -> None:
    assert ocr._name("Kalmunai*") == "Kalmunai"
    assert ocr._name("<alutara") == "Kalutara"
    assert ocr._name("Northern") == "Northern"
    assert [ocr._number(text) for text in ("N1", "1 086", "")] == ["Nil", "1086", "?"]


@needs_tesseract
@pytest.mark.parametrize("damage", ["clean, 300 dpi", "tilted 1 degree", "3% speckles"])
def test_reads_a_whole_page(damage: str) -> None:
    picture = ocr_benchmark.DAMAGES[damage](daily_page())
    report = read_daily(ocr.page_text(picture))
    assert report.as_of == date(2026, 12, 11)
    assert report.cumulative == dict.fromkeys(DAILY_UNITS, 250)
    assert report.check == Check.OK


def daily_text(colombo: int, total: int = 2800) -> str:
    counts = dict.fromkeys(DAILY_UNITS, 100) | {"Colombo": colombo}
    rows = [f"{unit} {cases} 3.57%" for unit, cases in counts.items()]
    return "\n".join(["As of 11.12.2026 midnight", f"2026 {total}", *rows])


def test_score_separates_noticed_and_unnoticed_mistakes() -> None:
    truth = daily_text(100)
    assert ocr_benchmark.score("daily", truth, truth) == ocr_benchmark.Score(28, 28, True, 0)
    assert ocr_benchmark.score("daily", truth, daily_text(10)).unnoticed == 0
    assert ocr_benchmark.score("daily", truth, daily_text(10, 2710)).unnoticed == 1
    assert ocr_benchmark.score("daily", truth, "noise") == ocr_benchmark.Score(28, 0, False, 0)


def pdf(content: str) -> bytes:
    """The smallest useful PDF with one page."""
    parts = [
        "<</Type/Catalog/Pages 2 0 R>>",
        "<</Type/Pages/Kids[3 0 R]/Count 1>>",
        "<</Type/Page/Parent 2 0 R/MediaBox[0 0 400 200]/Contents 4 0 R"
        "/Resources<</Font<</F 5 0 R>>>>>>",
        f"<</Length {len(content)}>>\nstream\n{content}\nendstream",
        "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    body, offsets = "%PDF-1.4\n", []
    for number, part in enumerate(parts, 1):
        offsets.append(len(body))
        body += f"{number} 0 obj\n{part}\nendobj\n"
    table = "".join(f"{offset:010} 00000 n \n" for offset in offsets)
    end = f"trailer<</Size 6/Root 1 0 R>>\nstartxref\n{len(body)}\n%%EOF"
    return f"{body}xref\n0 6\n0000000000 65535 f \n{table}{end}".encode()


def test_invisible_turn_does_not_break_the_text(tmp_path: Path) -> None:
    path = tmp_path / "turned.pdf"
    path.write_bytes(pdf("BT /F 12 Tf 1 0.00001 -0.00001 1 50 100 Tm (NIHS 1081) Tj ET"))
    assert page_text(path) == "NIHS 1081"


def test_unreadable_text_falls_back_to_ocr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    row = ndcu.ManifestRow(
        "daily", "2026-12-11", "2026-12-12T03:00:00Z", "", "", "a" * 64, 1, "https://x/a.pdf"
    )
    ndcu.write_manifest(tmp_path / "manifest.csv", [row])
    monkeypatch.setattr(build_cases, "page_text", lambda path: "noise")
    monkeypatch.setattr(build_cases, "picture_text", lambda path: daily_text(100))

    tables = build_cases.build(tmp_path, tmp_path / "manifest.csv")

    assert len(tables.daily) == 28
    assert [issue[2] for issue in tables.issues] == [
        "text not read: no 'As of' date",
        "read by OCR, please check",
    ]

"""Measure the OCR path on reports whose digital text we can already read.

Each PDF is drawn as a picture, sometimes damaged on purpose, and read by OCR.
The digital text is the correct answer, so every number can be compared.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

import cv2
import numpy as np

from epinet.build_cases import distinct_documents
from epinet.ingest.ndcu import ManifestRow, archive_path, read_manifest
from epinet.readers import Check, ReadError, ocr
from epinet.readers.daily import read_daily
from epinet.readers.page import page_text
from epinet.readers.weekly import read_weekly

Damage = Callable[[ocr.Image], ocr.Image]


def _low_resolution(image: ocr.Image) -> ocr.Image:
    height, width = image.shape[:2]
    small = cv2.resize(image, (width // 2, height // 2), interpolation=cv2.INTER_AREA)
    return np.asarray(cv2.resize(small, (width, height)), dtype=np.uint8)


def _blur(image: ocr.Image) -> ocr.Image:
    return np.asarray(cv2.GaussianBlur(image, (0, 0), 2.5), dtype=np.uint8)


def _tilt(image: ocr.Image) -> ocr.Image:
    height, width = image.shape[:2]
    turn = cv2.getRotationMatrix2D((width / 2, height / 2), 1.0, 1.0)
    white = (255, 255, 255)
    turned = cv2.warpAffine(image, turn, (width, height), borderValue=white)
    return np.asarray(turned, dtype=np.uint8)


def _speckle(share: float) -> Damage:
    def damage(image: ocr.Image) -> ocr.Image:
        noisy, chance = image.copy(), np.random.default_rng(0).random(image.shape[:2])
        noisy[chance < share / 2] = 0
        noisy[chance > 1 - share / 2] = 255
        return noisy

    return damage


DAMAGES: dict[str, Damage] = {
    "clean, 300 dpi": lambda image: image,
    "150 dpi": _low_resolution,
    "blurred": _blur,
    "tilted 1 degree": _tilt,
    "1% speckles": _speckle(0.01),
    "3% speckles": _speckle(0.03),
    "5% speckles": _speckle(0.05),
}


@dataclass(frozen=True)
class Score:
    """Counts for one report. Numbers in a report that was not read count as wrong."""

    cells: int
    correct: int
    was_read: bool
    unnoticed: int  # wrong numbers that passed the check against the printed total


def _cells(kind: str, text: str) -> tuple[object, dict[tuple[object, ...], tuple[int, Check]]]:
    if kind == "weekly":
        weekly = read_weekly(text)
        return weekly.week_end, {
            (v.unit, v.measure, v.week_end): (v.cases, v.check) for v in weekly.values
        }
    daily = read_daily(text)
    return daily.as_of, {(u,): (cases, daily.check) for u, cases in daily.cumulative.items()}


def score(kind: str, truth_text: str, ocr_text: str) -> Score:
    truth_date, truth = _cells(kind, truth_text)
    try:
        found_date, found = _cells(kind, ocr_text)
    except (ReadError, ValueError):
        return Score(len(truth), 0, False, 0)
    if found_date != truth_date:
        return Score(len(truth), 0, True, len(truth))
    wrong = [key for key, (cases, _) in truth.items() if found[key][0] != cases]
    unnoticed = sum(found[key][1] != Check.MISMATCH for key in wrong)
    return Score(len(truth), len(truth) - len(wrong), True, unnoticed)


def run(
    raw_dir: Path, manifest_path: Path, damages: Iterable[str], every: int = 1
) -> dict[tuple[str, str], list[tuple[ManifestRow, Score]]]:
    """Score every nth report of each kind under each kind of damage."""
    os.environ["OMP_THREAD_LIMIT"] = "1"  # one Tesseract thread per report is faster overall
    names = list(damages)
    drawing = Lock()  # the PDF library crashes when two threads draw
    manifest = read_manifest(manifest_path)

    def one(task: tuple[str, ManifestRow]) -> list[Score]:
        kind, row = task
        path = archive_path(raw_dir, row)
        with drawing:
            truth, picture = page_text(path), ocr.render(path)
        return [score(kind, truth, ocr.page_text(DAMAGES[name](picture))) for name in names]

    tasks = [
        (kind, row)
        for kind in ("weekly", "daily")
        for row in distinct_documents(manifest, kind)[::every]
    ]
    results: dict[tuple[str, str], list[tuple[ManifestRow, Score]]] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for (kind, row), scores in zip(tasks, pool.map(one, tasks), strict=True):
            for name, result in zip(names, scores, strict=True):
                results.setdefault((kind, name), []).append((row, result))
    return results

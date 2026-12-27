"""Photos from the public, made safe before they are stored.

1. Re-encoded, so no hidden data (EXIF: place, phone, time) is kept.
2. Faces and number plates are blurred, so a photo of a drain does not also show who was
   walking past or whose car was parked there. The detectors are OpenCV's classic Haar
   cascades, which run on the server in a few tens of milliseconds with no extra download.
   They miss some faces (turned away, small, dark) and many plates (the plate cascade was
   trained on Russian plates), so the blurring lowers the risk, it does not remove it. Health
   staff are told this, and a photo that was blurred says so.
3. A perceptual hash (pHash) of the stored picture is kept, to spot the same photo sent twice.
"""

from __future__ import annotations

import io
import warnings
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageFilter, ImageOps

MAX_BYTES = 5 * 1024 * 1024
MAX_SIDE = 1600
Image.MAX_IMAGE_PIXELS = 40_000_000
CASCADES = {
    "face": ("haarcascade_frontalface_default.xml", 6, 24),
    "profile": ("haarcascade_profileface.xml", 6, 24),
    "plate": ("haarcascade_russian_plate_number.xml", 4, 20),
}  # file, neighbours a hit needs (higher: fewer false hits), smallest side in pixels
HAAR = Path(cv2.__file__).parent / "data"  # the detectors that come with OpenCV 4
GROW = 0.25  # blur a little beyond the box, which is often tight
Box = tuple[int, int, int, int]  # left, top, width, height


class PhotoError(ValueError):
    pass


@dataclass(frozen=True)
class Cleaned:
    jpeg: bytes
    phash: int  # signed 64 bits, as PostgreSQL bigint keeps it
    blurred: int  # how many faces or plates were blurred


@cache
def _detector(name: str) -> cv2.CascadeClassifier:
    detector = cv2.CascadeClassifier(str(HAAR / CASCADES[name][0]))
    if detector.empty():
        raise RuntimeError(f"OpenCV could not load the {name} detector")
    return detector


def find(image: Image.Image) -> list[Box]:
    """Boxes around faces (front and side) and number plates."""
    grey = cv2.equalizeHist(np.asarray(image.convert("L")))
    boxes: list[Box] = []
    for name, (_file, neighbours, smallest) in CASCADES.items():
        searches = [grey]
        if name == "profile":  # the cascade knows faces turned one way only
            searches.append(cv2.flip(grey, 1))
        for i, picture in enumerate(searches):
            found = _detector(name).detectMultiScale(
                picture, scaleFactor=1.1, minNeighbors=neighbours, minSize=(smallest, smallest)
            )
            for x, y, w, h in found:
                left = int(grey.shape[1] - x - w) if i == 1 else int(x)
                boxes.append((left, int(y), int(w), int(h)))
    return boxes


def blur(image: Image.Image, boxes: list[Box]) -> Image.Image:
    """Each box is pixelated into big blocks and then smoothed: unreadable, not reversible."""
    out = image.copy()
    for x, y, w, h in boxes:
        dx, dy = int(w * GROW), int(h * GROW)
        area = (
            max(x - dx, 0),
            max(y - dy, 0),
            min(x + w + dx, out.width),
            min(y + h + dy, out.height),
        )
        part = out.crop(area)
        blocks = part.resize(
            (max(part.width // 12, 1), max(part.height // 12, 1)), Image.Resampling.BILINEAR
        )
        coarse = blocks.resize(part.size, Image.Resampling.NEAREST)
        out.paste(coarse.filter(ImageFilter.GaussianBlur(max(part.width, part.height) / 20)), area)
    return out


def _dct_matrix(n: int) -> np.ndarray:
    k = np.arange(n)
    matrix = np.cos(np.pi * (2 * k[None, :] + 1) * k[:, None] / (2 * n))
    matrix[0] *= 1 / np.sqrt(2)
    return np.asarray(matrix * np.sqrt(2 / n))


_DCT32 = _dct_matrix(32)


def phash(image: Image.Image) -> int:
    """The classic 64-bit pHash: a 32 x 32 grey copy, its lowest 8 x 8 frequencies, each bit
    above or below their median. Small changes (re-saving, resizing, a little colour change)
    move only a few bits; a different picture differs in about half of them."""
    small = np.asarray(
        image.convert("L").resize((32, 32), Image.Resampling.LANCZOS), dtype=np.float64
    )
    low = (_DCT32 @ small @ _DCT32.T)[:8, :8]
    bits = (low > np.median(low)).flatten()
    value = int("".join("1" if b else "0" for b in bits), 2)
    return value - (1 << 64) if value >= 1 << 63 else value


def similarity(a: int, b: int) -> float:
    """1 for the same picture, about 0.5 for unrelated ones (as demo.photo_similarity)."""
    return 1 - bin((a ^ b) & ((1 << 64) - 1)).count("1") / 64


def clean(data: bytes) -> Cleaned:
    """A JPEG of the picture alone: upright, at most 1600 px, no metadata, faces and plates
    blurred; and its pHash."""
    if len(data) > MAX_BYTES:
        raise PhotoError("The photo is larger than 5 MB.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            image = Image.open(io.BytesIO(data))
            if image.format not in ("JPEG", "PNG"):
                raise PhotoError("The photo must be a JPEG or PNG.")
            image.load()
    except (OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise PhotoError("The file is not a photo that can be read.") from exc
    upright = ImageOps.exif_transpose(image).convert("RGB")
    upright.thumbnail((MAX_SIDE, MAX_SIDE))
    # Only the pixels are copied into a new image, so no EXIF, ICC or XMP can follow.
    pixels = Image.frombytes("RGB", upright.size, upright.tobytes())
    boxes = find(pixels)
    safe = blur(pixels, boxes) if boxes else pixels
    out = io.BytesIO()
    safe.save(out, "JPEG", quality=85, optimize=True)
    return Cleaned(out.getvalue(), phash(safe), len(boxes))

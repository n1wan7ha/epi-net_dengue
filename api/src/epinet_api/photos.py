"""Photos from the public: re-encoded so no hidden data (EXIF: place, phone, time) is kept."""

from __future__ import annotations

import io
import warnings

from PIL import Image, ImageOps

MAX_BYTES = 5 * 1024 * 1024
MAX_SIDE = 1600
Image.MAX_IMAGE_PIXELS = 40_000_000


class PhotoError(ValueError):
    pass


def clean(data: bytes) -> bytes:
    """A JPEG of the picture alone: turned upright, at most 1600 px, with no metadata."""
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
    out = io.BytesIO()
    pixels.save(out, "JPEG", quality=85, optimize=True)
    return out.getvalue()

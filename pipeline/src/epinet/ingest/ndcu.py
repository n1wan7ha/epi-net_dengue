"""Archive documents published by the National Dengue Control Unit (NDCU).

The site replaces files without keeping old versions, so every distinct file is
stored once, named by its SHA-256 hash. The manifest is append-only: it records
what was public, when it was uploaded, and when we first saw it. Later stages
use those times to stop forecasts from seeing the future.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import time
from collections.abc import Collection, Iterator
from dataclasses import asdict, dataclass, fields
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from urllib.parse import unquote, urlsplit

import httpx

MEDIA_API = "https://www.dengue.health.gov.lk/wp-json/wp/v2/media"
USER_AGENT = "Mozilla/5.0 (compatible; research-archiver)"
PAGE_SIZE = 100

_WEEKLY = re.compile(r"weekly-dengue-update-(\d{4})-week-(\d{1,2})(?!\d)", re.IGNORECASE)
_DAILY = re.compile(
    r"daily-(?:dengue-)?update-(\d{4})\.?-(\d{1,2})\.?-(\d{1,2})(?!\d)", re.IGNORECASE
)
_MOH = re.compile(r"moh-wise.*\.csv$", re.IGNORECASE)
_ENTOMOLOGY = re.compile(r"^entomology_update", re.IGNORECASE)


class NdcuError(RuntimeError):
    """The NDCU site returned something we cannot trust."""


@dataclass(frozen=True)
class MediaItem:
    """One file listed by the site."""

    url: str
    uploaded_at: str
    modified_at: str


@dataclass(frozen=True)
class ManifestRow:
    """One archived version of one file. All times are UTC."""

    kind: str
    period_end: str
    uploaded_at: str
    modified_at: str
    retrieved_at: str
    sha256: str
    size_bytes: int
    url: str


def file_name(url: str) -> str:
    return unquote(urlsplit(url).path).rsplit("/", 1)[-1]


def classify(name: str) -> tuple[str, date | None] | None:
    """Return the document kind and the last day it covers, or None if not needed."""
    if match := _WEEKLY.search(name):
        # NDCU weeks run Monday to Sunday and match ISO weeks.
        return "weekly", date.fromisocalendar(int(match[1]), int(match[2]), 7)
    if match := _DAILY.search(name):
        return "daily", date(int(match[1]), int(match[2]), int(match[3]))
    if _MOH.search(name):
        return "moh_weekly", None
    if _ENTOMOLOGY.search(name):
        return "entomology", None
    return None


def list_media(client: httpx.Client) -> Iterator[MediaItem]:
    """List every document on the site. CSV files are 'text', PDFs 'application'."""
    for media_type in ("application", "text"):
        page = pages = 1
        while page <= pages:
            response = client.get(
                MEDIA_API,
                params={
                    "media_type": media_type,
                    "per_page": PAGE_SIZE,
                    "page": page,
                    "orderby": "date",
                    "order": "asc",
                    "_fields": "source_url,date_gmt,modified_gmt",
                },
            )
            response.raise_for_status()
            pages = int(response.headers.get("X-WP-TotalPages", "1"))
            for entry in response.json():
                yield MediaItem(
                    url=entry["source_url"],
                    uploaded_at=f"{entry['date_gmt']}Z",
                    modified_at=f"{entry['modified_gmt']}Z",
                )
            page += 1


def parse_manifest(text: str) -> list[ManifestRow]:
    return [
        ManifestRow(
            kind=row["kind"],
            period_end=row["period_end"],
            uploaded_at=row["uploaded_at"],
            modified_at=row["modified_at"],
            retrieved_at=row["retrieved_at"],
            sha256=row["sha256"],
            size_bytes=int(row["size_bytes"]),
            url=row["url"],
        )
        for row in csv.DictReader(io.StringIO(text, newline=""))
    ]


def read_manifest(path: Path) -> list[ManifestRow]:
    return parse_manifest(path.read_text(encoding="utf-8")) if path.exists() else []


def write_manifest(path: Path, rows: list[ManifestRow]) -> None:
    path.unlink(missing_ok=True)
    for row in rows:
        _append(path, row)


def _append(path: Path, row: ManifestRow) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    is_new = not path.exists()
    with path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, [field.name for field in fields(ManifestRow)], lineterminator="\n"
        )
        if is_new:
            writer.writeheader()
        writer.writerow(asdict(row))


def archive_key(row: ManifestRow) -> str:
    """Name of a stored file, the same on disk and in the cloud."""
    return f"{row.kind}/{row.sha256}{Path(file_name(row.url)).suffix.lower()}"


def archive_path(raw_dir: Path, row: ManifestRow) -> Path:
    return raw_dir / archive_key(row)


def save(target: Path, content: bytes) -> None:
    """Write a file in one step, so a crash cannot leave half of it."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".part")
    partial.write_bytes(content)
    partial.replace(target)


def _check_content(url: str, content: bytes) -> None:
    """Reject error pages that arrive with a 200 status."""
    start = content[:512].lstrip()
    is_pdf = file_name(url).lower().endswith(".pdf")
    if not content or (is_pdf and not start.startswith(b"%PDF-")) or start.startswith(b"<"):
        raise NdcuError(f"Unexpected content from {url}")


def archive(
    client: httpx.Client,
    raw_dir: Path,
    manifest_path: Path,
    *,
    recheck: bool = False,
    delay_seconds: float = 0.5,
    stored: Collection[str] = (),
) -> tuple[list[ManifestRow], list[str]]:
    """Download new or changed documents. Return the new rows and any failures.

    With recheck, known files are downloaded again to find silent replacements.
    One bad file does not stop the rest. Files named in stored are kept
    elsewhere, so they are not downloaded just because they are missing here.
    """
    rows = read_manifest(manifest_path)
    seen_versions = {(row.url, row.sha256) for row in rows}
    seen_listings = {
        (row.url, row.modified_at)
        for row in rows
        if archive_key(row) in stored or archive_path(raw_dir, row).exists()
    }
    added: list[ManifestRow] = []
    failures: list[str] = []

    listing = list(list_media(client))
    if not listing:
        raise NdcuError("The site listed no documents, so its address or format may have changed")
    for item in listing:
        try:
            found = classify(file_name(item.url))
            if found is None:
                continue
            if not recheck and (item.url, item.modified_at) in seen_listings:
                continue
            kind, period_end = found
            time.sleep(delay_seconds)
            response = client.get(item.url)
            response.raise_for_status()
            _check_content(item.url, response.content)
        except (httpx.HTTPError, NdcuError, ValueError) as error:
            failures.append(f"{item.url}: {error}")
            continue

        row = ManifestRow(
            kind=kind,
            period_end=period_end.isoformat() if period_end else "",
            uploaded_at=item.uploaded_at,
            modified_at=item.modified_at,
            retrieved_at=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            sha256=hashlib.sha256(response.content).hexdigest(),
            size_bytes=len(response.content),
            url=item.url,
        )
        target = archive_path(raw_dir, row)
        if not target.exists():
            save(target, response.content)
        if (row.url, row.sha256) not in seen_versions:
            _append(manifest_path, row)
            seen_versions.add((row.url, row.sha256))
            added.append(row)

    return added, failures


def missing_periods(rows: list[ManifestRow], kind: str, step_days: int) -> list[date]:
    """Return gaps between the first and last archived period of a kind."""
    have = {date.fromisoformat(r.period_end) for r in rows if r.kind == kind and r.period_end}
    if not have:
        return []
    count = (max(have) - min(have)).days // step_days
    expected = (min(have) + timedelta(days=step_days * i) for i in range(count + 1))
    return [day for day in expected if day not in have]

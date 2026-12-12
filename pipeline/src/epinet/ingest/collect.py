"""Keep the NDCU archive in cloud storage, so it does not depend on one computer.

The bucket holds every file version and the live manifest. Files are uploaded
before the manifest, so the manifest in the bucket never lists a missing file
unless that file could not be recovered, which is reported as a failure.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from epinet.ingest import ndcu
from epinet.storage import Bucket

MANIFEST = "manifest.csv"
LAST_SUCCESS = "last-success.txt"
CONTENT_TYPES = {".pdf": "application/pdf", ".csv": "text/csv"}


@dataclass(frozen=True)
class Result:
    added: list[ndcu.ManifestRow]
    uploaded: int
    failures: list[str]


def merge(*manifests: list[ndcu.ManifestRow]) -> list[ndcu.ManifestRow]:
    """Join manifests. For the same file version, keep the first time we saw it."""
    first: dict[tuple[str, str], ndcu.ManifestRow] = {}
    for row in sorted((r for rows in manifests for r in rows), key=lambda r: r.retrieved_at):
        first.setdefault((row.url, row.sha256), row)
    return list(first.values())


def _merge_into_local(bucket: Bucket, manifest_path: Path) -> None:
    if MANIFEST in bucket.names():
        remote = ndcu.parse_manifest(bucket.read(MANIFEST).decode("utf-8"))
        ndcu.write_manifest(manifest_path, merge(remote, ndcu.read_manifest(manifest_path)))


def _stored(bucket: Bucket, rows: list[ndcu.ManifestRow]) -> set[str]:
    return {f"{kind}/{name}" for kind in {r.kind for r in rows} for name in bucket.names(kind)}


def collect(
    site: httpx.Client,
    bucket: Bucket,
    raw_dir: Path,
    manifest_path: Path,
    *,
    recheck: bool = False,
    delay_seconds: float = 0.5,
) -> Result:
    """Archive new documents from the site and upload whatever the bucket lacks."""
    _merge_into_local(bucket, manifest_path)
    stored = _stored(bucket, ndcu.read_manifest(manifest_path))
    added, failures = ndcu.archive(
        site,
        raw_dir,
        manifest_path,
        recheck=recheck,
        delay_seconds=delay_seconds,
        stored=stored,
    )

    rows = ndcu.read_manifest(manifest_path)
    uploaded = 0
    for row in rows:
        key = ndcu.archive_key(row)
        if key in stored:
            continue
        local = ndcu.archive_path(raw_dir, row)
        if not local.exists():
            failures.append(f"{row.url}: version {row.sha256[:12]} is not stored anywhere we know")
            continue
        bucket.write(key, local.read_bytes(), CONTENT_TYPES[local.suffix])
        stored.add(key)
        uploaded += 1
    bucket.write(MANIFEST, manifest_path.read_bytes(), "text/csv")
    if not failures:
        bucket.write(LAST_SUCCESS, datetime.now(UTC).isoformat().encode(), "text/plain")
    return Result(added, uploaded, failures)


def time_since_success(bucket: Bucket) -> timedelta | None:
    """Return how long ago a collection last finished cleanly, or None if never."""
    if LAST_SUCCESS not in bucket.names():
        return None
    return datetime.now(UTC) - datetime.fromisoformat(bucket.read(LAST_SUCCESS).decode())


def pull(bucket: Bucket, raw_dir: Path, manifest_path: Path) -> int:
    """Download files this computer lacks. Return how many were saved."""
    _merge_into_local(bucket, manifest_path)
    rows = ndcu.read_manifest(manifest_path)
    stored = _stored(bucket, rows)
    saved = 0
    for row in rows:
        target = ndcu.archive_path(raw_dir, row)
        key = ndcu.archive_key(row)
        if target.exists() or key not in stored:
            continue
        content = bucket.read(key)
        if hashlib.sha256(content).hexdigest() != row.sha256:
            raise ndcu.NdcuError(f"Stored file {key} does not match its hash")
        ndcu.save(target, content)
        saved += 1
    return saved

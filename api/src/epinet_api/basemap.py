"""The offline map for the PHI phone: one file with Sri Lanka's streets, served by the demo.

`epinet-api basemap` cuts Sri Lanka out of a Protomaps daily build of OpenStreetMap
(ODbL) with the `pmtiles` tool, up to zoom 14 (about 70 MB), and writes the file and a
small description next to it. The API serves both behind the demo gate; the phone
downloads the file once over Wi-Fi and then draws the map with no network.
"""

from __future__ import annotations

import hashlib
import json
import platform
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter
from fastapi.responses import FileResponse

from epinet_api.config import Settings
from epinet_api.deps import Who
from epinet_api.errors import Problem

NAME = "sri-lanka"
BBOX = "79.4,5.8,82.0,9.95"  # west, south, east, north: the island, Jaffna and the islands
MAX_ZOOM = 14  # 70 MB on 26 Dec 2026; zoom 15 would be 176 MB, over the 150 MB limit
ATTRIBUTION = "© OpenStreetMap contributors (ODbL), Protomaps"

# The pmtiles tool, pinned with GitHub's SHA-256 for each file, so a changed download is refused.
TOOL_VERSION = "1.31.2"
TOOL_FILES = {
    ("Windows", "x86_64"): (
        f"go-pmtiles_{TOOL_VERSION}_Windows_x86_64.zip",
        "a658baa4d7e55020aef6ca17bd9ff9faa1582671266b36f58c52db0ac8e785a1",
    ),
    ("Linux", "x86_64"): (
        f"go-pmtiles_{TOOL_VERSION}_Linux_x86_64.tar.gz",
        "3ed7dbf4ec2e6dfe5e25b6f70d1ffc932729f93c86db353bf514dd71010a312f",
    ),
}
RELEASES = "https://github.com/protomaps/go-pmtiles/releases/download"
BUILDS = "https://build.protomaps.com"


def describe(folder: Path) -> dict[str, Any] | None:
    """The description written next to the map, or None when there is no map yet."""
    info = folder / f"{NAME}.json"
    tiles = folder / f"{NAME}.pmtiles"
    if not info.is_file() or not tiles.is_file():
        return None
    data: dict[str, Any] = json.loads(info.read_text(encoding="utf-8"))
    return data


def routes(settings: Settings) -> APIRouter:
    router = APIRouter(prefix="/api/v1/basemap")

    def folder() -> Path:
        if not settings.basemap_dir:
            raise Problem(404, "This demo has no offline map. Run `epinet-api basemap`.")
        return Path(settings.basemap_dir)

    @router.get("")
    def about(who: Who) -> dict[str, Any]:
        """Size, checksum and date of the offline map, so the phone can check its download."""
        found = describe(folder())
        if found is None:
            raise Problem(404, "This demo has no offline map. Run `epinet-api basemap`.")
        return {"demo_mode": True, **found, "url": f"/api/v1/basemap/{NAME}.pmtiles"}

    @router.get(f"/{NAME}.pmtiles")
    def download(who: Who) -> FileResponse:
        """The map file. Supports Range requests, so a broken download can resume."""
        path = folder() / f"{NAME}.pmtiles"
        if not path.is_file():
            raise Problem(404, "This demo has no offline map. Run `epinet-api basemap`.")
        return FileResponse(path, media_type="application/vnd.pmtiles")

    return router


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def tool(cache: Path) -> Path:
    """The pmtiles program for this computer, downloaded once and checked."""
    system, machine = platform.system(), platform.machine().lower()
    machine = {"amd64": "x86_64", "x86_64": "x86_64"}.get(machine, machine)
    if (system, machine) not in TOOL_FILES:
        raise SystemExit(f"No pinned pmtiles download for {system} {machine}.")
    name, expected = TOOL_FILES[(system, machine)]
    exe = cache / f"pmtiles-{TOOL_VERSION}" / ("pmtiles.exe" if system == "Windows" else "pmtiles")
    if exe.is_file():
        return exe
    exe.parent.mkdir(parents=True, exist_ok=True)
    archive = exe.parent / name
    urllib.request.urlretrieve(f"{RELEASES}/v{TOOL_VERSION}/{name}", archive)
    if sha256(archive) != expected:
        archive.unlink()
        raise SystemExit(f"{name} does not match its pinned SHA-256; refusing to run it.")
    if name.endswith(".zip"):
        with zipfile.ZipFile(archive) as z:
            z.extract(exe.name, exe.parent)
    else:
        with tarfile.open(archive) as t:
            t.extract(exe.name, exe.parent, filter="data")
    exe.chmod(0o755)
    archive.unlink()
    return exe


def build(out: Path, when: str, cache: Path, max_zoom: int = MAX_ZOOM) -> dict[str, Any]:
    """Cut Sri Lanka from the Protomaps build of date `when` (YYYYMMDD) into `out`."""
    out.mkdir(parents=True, exist_ok=True)
    exe = tool(cache)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        part = Path(tmp) / f"{NAME}.pmtiles"
        subprocess.run(
            [
                str(exe), "extract", f"{BUILDS}/{when}.pmtiles", str(part),
                f"--bbox={BBOX}", f"--maxzoom={max_zoom}",
            ],
            check=True,
        )  # fmt: skip
        info = {
            "name": NAME,
            "build": when,
            "max_zoom": max_zoom,
            "bbox": [float(v) for v in BBOX.split(",")],
            "bytes": part.stat().st_size,
            "sha256": sha256(part),
            "attribution": ATTRIBUTION,
            "made_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        shutil.move(str(part), out / f"{NAME}.pmtiles")
    (out / f"{NAME}.json").write_text(
        json.dumps(info, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return info

from datetime import date
from pathlib import Path

import httpx
import pytest

from epinet.ingest import ndcu

BASE = "https://www.dengue.health.gov.lk/wp-content/uploads/2026/12"
WEEKLY = f"{BASE}/Weekly-Dengue-Update-2026-Week-48.pdf"


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Weekly-Dengue-Update-2026-Week-48.pdf", ("weekly", date(2026, 11, 29))),
        ("weekly-dengue-update-2026-week-22.pdf", ("weekly", date(2026, 5, 31))),
        ("Weekly-Dengue-Update-2026-Week-38-2.pdf", ("weekly", date(2026, 9, 20))),
        ("Weekly-Dengue-Update-2026-Week-44_edited-AD-1.pdf", ("weekly", date(2026, 11, 1))),
        ("Daily-Update-2026.-12.-11-2.pdf", ("daily", date(2026, 12, 11))),
        ("daily-dengue-update-2026-06-08.pdf", ("daily", date(2026, 6, 8))),
        ("2026-MOH-Wise-\u2013-Weekly-Report-Notified-Cases-22.csv", ("moh_weekly", None)),
        ("Entomology_update_Oct-2026.pdf", ("entomology", None)),
        ("National-Strategic-Plan-on-Dengue.pdf", None),
    ],
)
def test_classify(name: str, expected: tuple[str, date | None] | None) -> None:
    assert ndcu.classify(name) == expected


class FakeSite:
    """Serves a media listing and files from memory."""

    def __init__(self, files: dict[str, bytes]) -> None:
        self.files = files
        self.downloads = 0

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self._handle))

    def _handle(self, request: httpx.Request) -> httpx.Response:
        if "wp-json" in request.url.path:
            is_pdf_list = request.url.params["media_type"] == "application"
            stamp = "2026-12-04T04:25:04"
            listing = [
                {"source_url": url, "date_gmt": stamp, "modified_gmt": stamp}
                for url in (self.files if is_pdf_list else {})
            ]
            return httpx.Response(200, json=listing, headers={"X-WP-TotalPages": "1"})
        self.downloads += 1
        return httpx.Response(200, content=self.files[str(request.url)])


def run(
    site: FakeSite, root: Path, *, recheck: bool = False
) -> tuple[list[ndcu.ManifestRow], list[str]]:
    with site.client() as client:
        return ndcu.archive(
            client, root / "raw", root / "manifest.csv", recheck=recheck, delay_seconds=0
        )


def test_second_run_downloads_nothing(tmp_path: Path) -> None:
    site = FakeSite({WEEKLY: b"%PDF-1.7 first"})
    added, failures = run(site, tmp_path)
    assert len(added) == 1
    assert not failures
    assert ndcu.archive_path(tmp_path / "raw", added[0]).read_bytes() == b"%PDF-1.7 first"

    assert run(site, tmp_path) == ([], [])
    assert site.downloads == 1


def test_recheck_keeps_both_versions_of_a_replaced_file(tmp_path: Path) -> None:
    site = FakeSite({WEEKLY: b"%PDF-1.7 first"})
    run(site, tmp_path)
    site.files[WEEKLY] = b"%PDF-1.7 silently replaced"

    added, _ = run(site, tmp_path, recheck=True)

    assert len(added) == 1
    rows = ndcu.read_manifest(tmp_path / "manifest.csv")
    assert len({row.sha256 for row in rows}) == 2
    assert all(ndcu.archive_path(tmp_path / "raw", row).exists() for row in rows)


def test_bad_file_is_reported_and_does_not_stop_the_rest(tmp_path: Path) -> None:
    broken = f"{BASE}/Weekly-Dengue-Update-2026-Week-47.pdf"
    site = FakeSite({broken: b"<html>Site error</html>", WEEKLY: b"%PDF-1.7 fine"})

    added, failures = run(site, tmp_path)

    assert [row.url for row in added] == [WEEKLY]
    assert len(failures) == 1
    assert broken in failures[0]


def test_lost_local_file_is_restored_without_a_duplicate_row(tmp_path: Path) -> None:
    site = FakeSite({WEEKLY: b"%PDF-1.7 first"})
    added, _ = run(site, tmp_path)
    target = ndcu.archive_path(tmp_path / "raw", added[0])
    target.unlink()

    assert run(site, tmp_path) == ([], [])
    assert target.exists()
    assert len(ndcu.read_manifest(tmp_path / "manifest.csv")) == 1


def test_missing_periods(tmp_path: Path) -> None:
    files = {
        f"{BASE}/Weekly-Dengue-Update-2026-Week-{week}.pdf": f"%PDF-1.7 {week}".encode()
        for week in (45, 46, 48)
    }
    added, _ = run(FakeSite(files), tmp_path)
    assert ndcu.missing_periods(added, "weekly", 7) == [date(2026, 11, 22)]

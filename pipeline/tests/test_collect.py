import json
from pathlib import Path

import httpx
import pytest
from test_ndcu import BASE, WEEKLY, FakeSite

from epinet import cli
from epinet.ingest import collect, ndcu
from epinet.storage import Bucket


class FakeCloud:
    """Keeps bucket files in memory and answers like the storage API."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.writes: list[str] = []

    def bucket(self) -> Bucket:
        return Bucket(
            "https://project.supabase.co/", "key", "b", transport=httpx.MockTransport(self._handle)
        )

    def _handle(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["apikey"] == "key"
        assert "authorization" not in request.headers
        assert "Mozilla" not in request.headers["user-agent"]
        path = request.url.path.removeprefix("/storage/v1/object/")
        if path == "list/b":
            folder = json.loads(request.content)["prefix"]
            start = f"{folder}/" if folder else ""
            inside = [n.removeprefix(start) for n in self.files if n.startswith(start)]
            names = {name.split("/")[0]: "/" in name for name in inside}
            return httpx.Response(
                200, json=[{"name": n, "id": None if d else "1"} for n, d in names.items()]
            )
        if request.method == "GET":
            return httpx.Response(200, content=self.files[path.removeprefix("authenticated/b/")])
        name = path.removeprefix("b/")
        self.files[name] = request.content
        self.writes.append(name)
        return httpx.Response(200, json={})


def run(site: FakeSite, cloud: FakeCloud, root: Path, *, recheck: bool = False) -> collect.Result:
    with site.client() as client, cloud.bucket() as bucket:
        return collect.collect(
            client, bucket, root / "raw", root / "manifest.csv", recheck=recheck, delay_seconds=0
        )


def test_fresh_computer_downloads_only_new_documents(tmp_path: Path) -> None:
    site, cloud = FakeSite({WEEKLY: b"%PDF-1.7 48"}), FakeCloud()
    assert run(site, cloud, tmp_path / "monday").uploaded == 1
    assert cloud.writes[-2:] == [collect.MANIFEST, collect.LAST_SUCCESS]

    site.files[f"{BASE}/Weekly-Dengue-Update-2026-Week-49.pdf"] = b"%PDF-1.7 49"
    result = run(site, cloud, tmp_path / "tuesday")

    assert (len(result.added), result.uploaded, result.failures) == (1, 1, [])
    assert site.downloads == 2
    assert len(ndcu.parse_manifest(cloud.files[collect.MANIFEST].decode())) == 2


def test_replaced_file_is_kept_next_to_the_old_one(tmp_path: Path) -> None:
    site, cloud = FakeSite({WEEKLY: b"%PDF-1.7 first"}), FakeCloud()
    run(site, cloud, tmp_path / "a")
    site.files[WEEKLY] = b"%PDF-1.7 second"
    result = run(site, cloud, tmp_path / "b", recheck=True)
    assert (len(result.added), result.failures) == (1, [])
    assert len([name for name in cloud.files if name.startswith("weekly/")]) == 2


def test_lost_version_is_reported(tmp_path: Path) -> None:
    site, cloud = FakeSite({WEEKLY: b"%PDF-1.7 first"}), FakeCloud()
    run(site, cloud, tmp_path / "a")
    cloud.files = {collect.MANIFEST: cloud.files[collect.MANIFEST]}
    site.files[WEEKLY] = b"%PDF-1.7 second"
    assert len(run(site, cloud, tmp_path / "b").failures) == 1
    with cloud.bucket() as bucket:
        assert collect.time_since_success(bucket) is None


def test_pull_restores_files_and_rejects_damaged_ones(tmp_path: Path) -> None:
    site, cloud = FakeSite({WEEKLY: b"%PDF-1.7 first"}), FakeCloud()
    row = run(site, cloud, tmp_path / "a").added[0]
    with cloud.bucket() as bucket:
        assert collect.pull(bucket, tmp_path / "b" / "raw", tmp_path / "b" / "m.csv") == 1
        assert ndcu.archive_path(tmp_path / "b" / "raw", row).read_bytes() == b"%PDF-1.7 first"
        cloud.files[ndcu.archive_key(row)] = b"damaged"
        with pytest.raises(ndcu.NdcuError):
            collect.pull(bucket, tmp_path / "c" / "raw", tmp_path / "c" / "m.csv")


def test_merge_keeps_the_first_time_a_version_was_seen() -> None:
    early = ndcu.ManifestRow("weekly", "", "", "", "2026-12-12T00:00:00Z", "a", 1, WEEKLY)
    late = ndcu.ManifestRow("weekly", "", "", "", "2026-12-13T00:00:00Z", "a", 1, WEEKLY)
    assert collect.merge([late], [early]) == [early]


def test_empty_listing_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(ndcu.NdcuError):
        run(FakeSite({}), FakeCloud(), tmp_path)


def test_recent_success_is_skipped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    site, cloud = FakeSite({WEEKLY: b"%PDF-1.7 48"}), FakeCloud()
    monkeypatch.setattr(cli, "_site", site.client)
    monkeypatch.setattr(cli, "_bucket", cloud.bucket)
    command = ["epinet", "--data-dir", str(tmp_path), "ndcu-collect", "--skip-hours", "10"]
    monkeypatch.setattr("sys.argv", command)

    assert cli.main() == 0
    assert "Archived 1" in capsys.readouterr().out
    assert cli.main() == 0
    assert "Skipped" in capsys.readouterr().out

    cloud.files[collect.LAST_SUCCESS] = b"2026-01-01T00:00:00+00:00"
    assert cli.main() == 0
    assert "Archived 0" in capsys.readouterr().out

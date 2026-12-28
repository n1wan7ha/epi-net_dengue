import csv
import json
import threading
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest

from epinet import hand_check_page as page
from epinet.hand_check import SHEET_HEADER


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    with (tmp_path / "sheet.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(SHEET_HEADER)
        for n in (1, 2):
            writer.writerow(
                (n, "week-01.pdf", "Galle", n, "2026, week 01", "", "x.pdf", "a", "weekly", "d")
            )
    return tmp_path


@pytest.fixture
def client(folder: Path) -> Iterator[httpx.Client]:
    server = page.make_server(folder, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with httpx.Client(base_url=f"http://127.0.0.1:{server.server_address[1]}") as found:
        yield found
    server.shutdown()
    server.server_close()


def send(client: httpx.Client, cell: str, text: str, **headers: str) -> int:
    body = json.dumps({"id": cell, "you_read": text})
    return client.post("/save", content=body, headers=headers).status_code


def test_an_entry_changes_only_its_own_cell(client: httpx.Client, folder: Path) -> None:
    before = page.read_sheet(folder / "sheet.csv")
    assert send(client, "2", " 1,234* ") == 200
    after = page.read_sheet(folder / "sheet.csv")
    assert after == [before[0], before[1] | {"you_read": "1,234*"}]
    assert send(client, "2", "") == 200  # an entry can be cleared
    assert page.read_sheet(folder / "sheet.csv") == before


def test_bad_entries_are_not_saved(client: httpx.Client, folder: Path) -> None:
    before = (folder / "sheet.csv").read_bytes()
    assert send(client, "1", "12o") == 422
    assert send(client, "9", "12") == 422
    assert send(client, "1", "12", Origin="https://example.org") == 403
    assert (folder / "sheet.csv").read_bytes() == before
    for good in ("Nil", "-", "0", "7*"):
        assert page.problem(good) is None


def test_the_page_never_shows_more_than_the_place(client: httpx.Client) -> None:
    assert set(client.get("/cells").json()[0]) == {
        "id", "file", "row", "column", "column_heading", "you_read",
    }  # fmt: skip
    assert "Hand check" in client.get("/").text
    assert client.get("/page/../sheet.csv").status_code == 404

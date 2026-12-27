"""The bulletin check: what is read from an upload, what a person sees, and who decides."""

from __future__ import annotations

import uuid
from typing import Any

import psycopg
import pytest
from conftest import as_role, sign_in, user_id
from epinet.readers import ReadError
from epinet.readers.weekly import read_weekly
from epinet.units import WEEKLY_UNITS
from fastapi.testclient import TestClient

from epinet_api import bulletins

Headers = dict[str, dict[str, str]]


def lines(week: int = 20, wrong: int = 0) -> list[str]:
    """A made-up bulletin: unit n has n cases in every column. `wrong` spoils one total."""
    rows = [f"{unit} {n} {n} {n}* {n} {n} {n}" for n, unit in enumerate(WEEKLY_UNITS, 1)]
    total = sum(range(1, 27))
    return [
        f"Week {week} (11th - 17th May 2026)",
        *rows,
        f"Total {total} {total} {total} {total} {total + wrong} {total}",
    ]


def pdf(text: list[str]) -> bytes:
    """The smallest useful PDF with these lines on one page. A random comment makes it new."""
    shown = " ".join(
        f"({t.replace('(', chr(92) + '(').replace(')', chr(92) + ')')}) '" for t in text
    )
    content = f"BT /F 10 Tf 14 TL 50 800 Td {shown} ET"
    parts = [
        "<</Type/Catalog/Pages 2 0 R>>",
        "<</Type/Pages/Kids[3 0 R]/Count 1>>",
        "<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R"
        "/Resources<</Font<</F 5 0 R>>>>>>",
        f"<</Length {len(content)}>>\nstream\n{content}\nendstream",
        "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    body, offsets = f"%PDF-1.4\n%{uuid.uuid4()}\n", []
    for number, part in enumerate(parts, 1):
        offsets.append(len(body))
        body += f"{number} 0 obj\n{part}\nendobj\n"
    table = "".join(f"{offset:010} 00000 n \n" for offset in offsets)
    end = f"trailer<</Size 6/Root 1 0 R>>\nstartxref\n{len(body)}\n%%EOF"
    return f"{body}xref\n0 6\n0000000000 65535 f \n{table}{end}".encode()


def upload(
    client: TestClient, headers: dict[str, str], content: bytes, week: str = "2026-W20"
) -> dict[str, Any]:
    r = client.post(
        "/api/v1/admin/ingest/upload",
        data={"reporting_week": week},
        files={"pdf_file": ("bulletin.pdf", content, "application/pdf")},
        headers=headers,
    )
    assert r.status_code == 202, r.text
    found: dict[str, Any] = r.json()
    return found


def decide(client: TestClient, h: dict[str, str], document: str, **body: Any) -> int:
    return client.post(f"/api/v1/uploads/{document}/review", json=body, headers=h).status_code


# Reading -----------------------------------------------------------------------------------


def test_a_clean_bulletin_is_read_and_shown(client: TestClient, headers: Headers) -> None:
    sent = upload(client, headers["admin"], pdf(lines()))
    assert sent["status"] == "READ"
    seen = client.get(f"/api/v1/uploads/{sent['document_id']}", headers=headers["admin"]).json()
    assert seen["read_method"] == "text" and seen["notes"] == []
    assert seen["read_week_end"] == "2026-05-17"
    assert [r["unit"] for r in seen["rows"]] == list(WEEKLY_UNITS)  # the printed order
    colombo = next(r for r in seen["rows"] if r["unit"] == "Colombo")
    assert [v["cases"] for v in colombo["values"]] == [1] * 6
    assert [v["starred"] for v in colombo["values"]] == [False, False, True, False, False, False]
    assert [c["measure"] for c in seen["columns"]] == ["weekly"] * 4 + ["cumulative"] * 2
    assert seen["columns"][3]["week_end"] == "2026-05-17"
    assert all(c["added"] == c["printed"] == 351 for c in seen["columns"])


def test_the_page_shows_where_each_row_was_read(client: TestClient, headers: Headers) -> None:
    sent = upload(client, headers["admin"], pdf(lines()))
    page = client.get(f"/api/v1/uploads/{sent['document_id']}/page", headers=headers["admin"])
    shown = page.json()
    assert shown["image"].startswith("data:image/jpeg;base64,")
    assert set(shown["boxes"]) == {*WEEKLY_UNITS, "Total"}
    for left, top, right, bottom in shown["boxes"].values():
        assert 0 <= left < right <= shown["width"] and 0 <= top < bottom <= shown["height"]
    tops = [shown["boxes"][unit][1] for unit in WEEKLY_UNITS]
    assert tops == sorted(tops)  # printed in this order


def test_a_wrong_total_needs_review_and_is_not_corrected() -> None:
    reading = bulletins.read(pdf(lines(wrong=9)), "2026-W20")
    assert reading.status == "NEEDS_REVIEW"
    assert reading.notes == ["Cumulative to 2025-05-18: rows add to 351, total says 360."]
    assert reading.totals == (351, 351, 351, 351, 360, 351)
    assert sum(v.cases for v in reading.values) == 6 * 351


def test_the_wrong_week_needs_review() -> None:
    reading = bulletins.read(pdf(lines()), "2026-W21")
    assert reading.status == "NEEDS_REVIEW"
    assert reading.notes == ["You entered 2026-W21, but the bulletin says 2026-W20."]


def test_unusable_text_is_read_from_the_picture(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bulletins, "_read_picture", lambda content: read_weekly("\n".join(lines())))
    reading = bulletins.read(pdf(["noise"]), "2026-W20")
    assert (reading.status, reading.method, len(reading.values)) == ("NEEDS_REVIEW", "ocr", 156)
    assert "OCR" in reading.notes[1]


def test_an_unreadable_file_is_kept_as_failed(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(content: bytes) -> None:
        raise ReadError("no week heading")

    monkeypatch.setattr(bulletins, "_read_picture", fail)
    for content in (b"%PDF-1.4 damaged", pdf(["noise"]), pdf(lines(week=60))):
        reading = bulletins.read(content, "2026-W20")
        assert reading.status == "FAILED" and reading.values == () and reading.notes


def test_a_huge_page_is_not_drawn() -> None:
    huge = pdf(lines()).replace(b"[0 0 595 842]", b"[0 0 9999 999]")
    assert bulletins.read(huge, "2026-W20").notes == ["Page 1 is larger than A3."]
    with pytest.raises(ValueError):
        bulletins.draw(huge, boxes=False)


# Deciding ----------------------------------------------------------------------------------


def test_only_the_admin_decides_and_only_staff_see(client: TestClient, headers: Headers) -> None:
    document = upload(client, headers["moh_officer"], pdf(lines()))["document_id"]
    expected = {
        "anon": (401, 401),
        "citizen": (403, 403),
        "phi": (403, 403),
        "rdhs": (403, 403),
        "moh_officer": (200, 403),
        "admin": (200, 201),
    }
    for role, (see, review) in expected.items():
        for path in ("", "/page"):
            r = client.get(f"/api/v1/uploads/{document}{path}", headers=headers[role])
            assert r.status_code == see, role
        assert decide(client, headers[role], document, decision="APPROVED") == review, role
    other = sign_in(client, "moh.kandy.1")  # an officer sees only their own uploads
    for path in ("", "/page"):
        r = client.get(f"/api/v1/uploads/{document}{path}", headers=other)
        assert r.status_code == 404


def test_a_doubtful_bulletin_needs_a_reason(client: TestClient, headers: Headers) -> None:
    admin = headers["admin"]
    document = upload(client, admin, pdf(lines(wrong=9)))["document_id"]
    flag = [{"unit": "Galle", "position": 4}]
    assert decide(client, admin, document, decision="APPROVED") == 422
    assert decide(client, admin, document, decision="APPROVED", note="  ") == 422
    assert decide(client, admin, document, decision="FLAGGED", flags=flag) == 422
    assert decide(client, admin, document, decision="APPROVED", note="ok", flags=flag) == 422
    unknown = [{"unit": "Atlantis", "position": 0}]
    assert decide(client, admin, document, decision="FLAGGED", note="x", flags=unknown) == 422

    note = "Galle looks too low."
    assert decide(client, admin, document, decision="FLAGGED", note=note, flags=flag) == 201
    assert decide(client, admin, document, decision="APPROVED", note="Printed that way.") == 201
    seen = client.get(f"/api/v1/uploads/{document}", headers=admin).json()
    assert [r["decision"] for r in seen["reviews"]] == ["APPROVED", "FLAGGED"]  # both are kept
    assert seen["reviews"][1]["flags"] == flag
    galle = next(r for r in seen["rows"] if r["unit"] == "Galle")
    assert galle["values"][4]["cases"] == 7  # flagged, not changed
    listed = client.get("/api/v1/uploads", headers=admin).json()["uploads"]
    assert next(u for u in listed if u["document_id"] == document)["decision"] == "APPROVED"
    log = client.get("/api/v1/audit", headers=admin).json()["events"]
    assert [e["action"] for e in log[:2]] == ["approve bulletin", "flag bulletin"]


def test_a_failed_file_cannot_be_approved(client: TestClient, headers: Headers) -> None:
    admin = headers["admin"]
    document = upload(client, admin, b"%PDF-1.4 " + uuid.uuid4().bytes)["document_id"]
    assert decide(client, admin, document, decision="APPROVED", note="fine") == 409
    assert decide(client, admin, document, decision="FLAGGED", note="Damaged file.") == 201
    page = client.get(f"/api/v1/uploads/{document}/page", headers=admin)
    assert page.status_code == 422


def test_the_database_itself_keeps_the_numbers(
    client: TestClient, headers: Headers, owner: psycopg.Connection[Any]
) -> None:
    """With the API skipped: nobody edits a number, and an officer cannot decide."""
    document = upload(client, headers["moh_officer"], pdf(lines()))["document_id"]
    officer = user_id(owner, "moh.colombo.1")
    claims = {"sub": officer, "app_role": "moh_officer"}
    attempts = [
        ("update demo.upload_values set cases = 0 where document_id = %s", [document]),
        ("delete from demo.upload_values where document_id = %s", [document]),
        (
            "insert into demo.upload_values"
            " values (%s, 'Extra', 0, 'weekly', now(), 1, false, 'ok')",
            [document],
        ),
        (
            "insert into demo.upload_reviews (document_id, decision, reviewed_by)"
            " values (%s, 'APPROVED', %s)",
            [document, officer],
        ),
    ]
    for statement, values in attempts:
        with pytest.raises(psycopg.errors.InsufficientPrivilege), owner.transaction():
            as_role(owner, claims)
            owner.execute(statement, values)

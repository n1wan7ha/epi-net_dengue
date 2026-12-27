"""The bulletin check (FR7): read an uploaded NDCU bulletin, show the page beside the
numbers, and keep a person's decision.

The reader is the pipeline's own (`epinet.readers.weekly`). It takes the PDF's text; only
if that cannot be used is the page read as a picture with Tesseract. A number is never
corrected here: an administrator approves the reading, or flags what looks wrong.
Nothing in the demo feeds the real forecasts.
"""

import base64
import io
import logging
import uuid
from dataclasses import dataclass, field
from datetime import date
from typing import Annotated, Any, Literal

import pdfplumber
from epinet.readers import ReadError, ocr
from epinet.readers.page import level, page_text
from epinet.readers.weekly import WeeklyReport, WeeklyValue, read_weekly, row_boxes
from epinet.units import WEEKLY_UNITS
from fastapi import APIRouter
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, StringConstraints

from epinet_api.auth import Caller
from epinet_api.db import Database
from epinet_api.deps import Db, Who, allow
from epinet_api.errors import Problem

router = APIRouter(prefix="/api/v1")
log = logging.getLogger(__name__)

COLUMNS = 6
PICTURE_DPI = 150
MAX_SIDE = 1300  # PDF points, a little over A3: a huge page would fill the memory when drawn


@dataclass(frozen=True)
class Reading:
    status: Literal["READ", "NEEDS_REVIEW", "FAILED"]
    method: Literal["text", "ocr"] | None = None
    week_end: date | None = None
    values: tuple[WeeklyValue, ...] = ()
    totals: tuple[int | None, ...] = ()
    notes: list[str] = field(default_factory=list)


def read(content: bytes, reporting_week: str) -> Reading:
    """Read page 1. A file that cannot be read is kept and marked, never refused."""
    try:
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            if max(pdf.pages[0].width, pdf.pages[0].height) > MAX_SIDE:
                return Reading("FAILED", notes=["Page 1 is larger than A3."])
        text = page_text(io.BytesIO(content))
    except Exception:  # damaged files fail in many ways inside the PDF library
        log.info("an uploaded PDF could not be opened", exc_info=True)
        return Reading("FAILED", notes=["The PDF could not be opened."])

    method: Literal["text", "ocr"] = "text"
    notes = []
    try:
        report = read_weekly(text)
    except (ReadError, ValueError) as error:  # ValueError: a heading such as Week 60
        notes.append(f"The PDF's text could not be used: {error}.")
        method = "ocr"
        try:
            report = _read_picture(content)
        except Exception as failure:
            log.info("OCR of an uploaded PDF failed", exc_info=True)
            reason = failure if isinstance(failure, ReadError | RuntimeError) else "unexpected page"
            return Reading("FAILED", notes=[*notes, f"Reading the picture failed: {reason}."])
        notes.append("Read from the picture (OCR): compare every number with the page.")

    notes += [f"{note[0].upper()}{note[1:]}." for note in report.notes]
    year, week, _ = report.week_end.isocalendar()
    if reporting_week != f"{year}-W{week:02d}":
        notes.append(f"You entered {reporting_week}, but the bulletin says {year}-W{week:02d}.")
    return Reading(
        "NEEDS_REVIEW" if notes else "READ",
        method,
        report.week_end,
        report.values,
        report.totals,
        notes,
    )


def _read_picture(content: bytes) -> WeeklyReport:
    return read_weekly(ocr.page_text(ocr.render(io.BytesIO(content))))


def store(
    database: Database, who: Caller, content: bytes, digest: str, name: str, week: str
) -> tuple[dict[str, Any], bool]:
    """Keep the file with its reading. True if the same file was already there."""
    find = "select document_id, status from demo.uploads where sha256 = %s"
    with database.as_caller(who) as conn:
        found = conn.execute(find, [digest]).fetchone()
    if found is not None:
        return found, True
    reading = read(content, week)  # takes a second or more, so no connection is held
    with database.as_caller(who) as conn:
        row = conn.execute(
            """insert into demo.uploads
                   (sha256, reporting_week, file_name, content, uploaded_by, status,
                    read_method, read_week_end, printed_totals, notes)
               values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               on conflict (sha256) do nothing
               returning document_id, status""",
            [
                digest,
                week,
                name,
                content,
                who.user_id,
                reading.status,
                reading.method,
                reading.week_end,
                list(reading.totals) or None,
                reading.notes,
            ],
        ).fetchone()
        if row is None:
            row = conn.execute(find, [digest]).fetchone()
            if row is None:
                raise Problem(409, "Someone else has already uploaded this file.")
            return row, True
        with conn.cursor() as cursor:
            cursor.executemany(
                """insert into demo.upload_values
                       (document_id, unit, position, measure, week_end, cases, starred,
                        check_result)
                   values (%s, %s, %s, %s, %s, %s, %s, %s)""",
                [
                    [
                        row["document_id"],
                        v.unit,
                        index % COLUMNS,
                        v.measure,
                        v.week_end,
                        v.cases,
                        v.starred,
                        v.check.value,
                    ]
                    for index, v in enumerate(reading.values)  # unit by unit, left to right
                ],
            )
        return row, False


@router.get("/uploads/{document_id}")
def one_upload(document_id: uuid.UUID, who: Who, database: Db) -> dict[str, Any]:
    """The numbers read from one bulletin, column by column, and the decisions so far."""
    allow(who, "moh_officer", "admin")
    with database.as_caller(who) as conn:
        upload = conn.execute(
            """select document_id, file_name, reporting_week, status, read_method,
                      read_week_end, printed_totals, notes, created_at
               from demo.uploads where document_id = %s""",
            [document_id],
        ).fetchone()
        if upload is None:
            raise Problem(404, "No such upload.")
        values = conn.execute(
            """select unit, position, measure, week_end, cases, starred, check_result
               from demo.upload_values where document_id = %s""",
            [document_id],
        ).fetchall()
        reviews = conn.execute(
            """select r.decision, r.note, r.flags, r.reviewed_at, u.display_name as reviewer
               from demo.upload_reviews r left join demo.users u on u.id = r.reviewed_by
               where r.document_id = %s order by r.id desc""",
            [document_id],
        ).fetchall()
    totals = upload.pop("printed_totals") or [None] * COLUMNS
    columns: list[dict[str, Any]] = []
    rows: dict[str, list[dict[str, Any] | None]] = {}
    for v in values:
        cell = {"cases": v["cases"], "starred": v["starred"]}
        rows.setdefault(v["unit"], [None] * COLUMNS)[v["position"]] = cell
    for position in range(COLUMNS if values else 0):
        column = [v for v in values if v["position"] == position]
        columns.append(
            {
                "measure": column[0]["measure"],
                "week_end": column[0]["week_end"],
                "check": column[0]["check_result"],
                "added": sum(v["cases"] for v in column),
                "printed": totals[position],
            }
        )
    return {
        "demo_mode": True,
        **upload,
        "columns": columns,
        "rows": [  # in the order they are printed, to compare line by line
            {"unit": unit, "values": rows[unit]} for unit in WEEKLY_UNITS if unit in rows
        ],
        "reviews": reviews,
        "may_review": who.role == "admin",
    }


@router.get("/uploads/{document_id}/page")
def page(document_id: uuid.UUID, who: Who, database: Db) -> dict[str, Any]:
    """Page 1 as a picture, and where each row was read, in the picture's pixels."""
    allow(who, "moh_officer", "admin")
    with database.as_caller(who) as conn:
        row = conn.execute(
            "select content, read_method from demo.uploads where document_id = %s", [document_id]
        ).fetchone()
    if row is None:
        raise Problem(404, "No such upload.")
    try:
        return {"demo_mode": True, **draw(row["content"], boxes=row["read_method"] == "text")}
    except Exception:
        log.info("an uploaded PDF could not be drawn", exc_info=True)
        raise Problem(422, "This file's first page cannot be shown.") from None


def draw(content: bytes, boxes: bool) -> dict[str, Any]:
    with pdfplumber.open(io.BytesIO(content)) as pdf:
        first = pdf.pages[0]
        if max(first.width, first.height) > MAX_SIDE:
            raise ValueError("page too large")
        with ocr.DRAWING:
            image = first.to_image(resolution=PICTURE_DPI).original.convert("RGB")
        scale = image.width / float(first.width)
        found = row_boxes(level(first)) if boxes else {}
    out = io.BytesIO()
    image.save(out, "JPEG", quality=80)
    return {
        "image": "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode(),
        "width": image.width,
        "height": image.height,
        "boxes": {name: [round(edge * scale) for edge in box] for name, box in found.items()},
    }


class Flag(BaseModel):
    unit: str = Field(max_length=40)
    position: int = Field(ge=0, lt=COLUMNS)


class Review(BaseModel):
    decision: Literal["APPROVED", "FLAGGED"]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
    flags: list[Flag] = Field(default=[], max_length=200)


@router.post("/uploads/{document_id}/review", status_code=201)
def review(document_id: uuid.UUID, body: Review, who: Who, database: Db) -> dict[str, Any]:
    allow(who, "admin")
    flags = {(f.unit, f.position) for f in body.flags}
    with database.as_caller(who) as conn:
        upload = conn.execute(
            "select status from demo.uploads where document_id = %s", [document_id]
        ).fetchone()
        if upload is None:
            raise Problem(404, "No such upload.")
        if body.decision == "APPROVED":
            if upload["status"] in ("QUEUED", "FAILED"):
                raise Problem(409, "No numbers were read from this file, so it cannot be approved.")
            if flags:
                raise Problem(422, "Remove the flags first, or flag the bulletin.")
            if upload["status"] == "NEEDS_REVIEW" and not body.note:
                raise Problem(422, "Write why the doubtful numbers are acceptable.")
        elif not body.note:
            raise Problem(422, "Write what looks wrong.")
        known = {
            (v["unit"], v["position"])
            for v in conn.execute(
                "select unit, position from demo.upload_values where document_id = %s",
                [document_id],
            ).fetchall()
        }
        if not flags <= known:
            raise Problem(422, "A flag points to a number that is not in this bulletin.")
        conn.execute(
            """insert into demo.upload_reviews (document_id, decision, note, flags, reviewed_by)
               values (%s, %s, %s, %s, %s)""",
            [
                document_id,
                body.decision,
                body.note,
                Jsonb([{"unit": unit, "position": position} for unit, position in sorted(flags)]),
                who.user_id,
            ],
        )
    return {"demo_mode": True, "document_id": str(document_id), "decision": body.decision}

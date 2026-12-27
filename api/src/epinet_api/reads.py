"""What the demo screens read, beyond the seven endpoints of the report.

Every query runs as the caller, so row-level security decides the rows: an MOH officer's
triage list is their area only, a PHI sees only their own tasks, and so on.
"""

import base64
import uuid
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel

from epinet_api import ifrc
from epinet_api.deps import Db, Who, allow
from epinet_api.errors import Problem

router = APIRouter(prefix="/api/v1")

# Escalation of a cluster nobody has looked at yet, by hours since its first report
# (Contextual Report, MOH triage): the area officer first, then their supervisor, the
# district epidemiologist (RDHS), and finally the central audit list.
SLA_LEVELS = ((48, "ON_TIME"), (72, "SUPERVISOR"), (96, "RDHS"))


def sla_level(status: str, age_hours: float) -> str | None:
    if status != "NEW":
        return None
    for limit, level in SLA_LEVELS:
        if age_hours < limit:
            return level
    return "AUDIT"


@router.get("/me")
def me(who: Who, database: Db) -> dict[str, Any]:
    if who.role == "anon":
        return {"demo_mode": True, "role": "anon"}
    with database.as_caller(who) as conn:
        row = conn.execute(
            """select u.username, u.display_name, u.app_role as role, u.moh_id, u.district_code,
                      m.name as moh_name, d.name_en as district
               from demo.users u
               left join demo.moh_areas m on m.id = u.moh_id
               left join demo.districts d on d.code = u.district_code
               where u.id = demo.uid()"""
        ).fetchone()
    if row is None:
        raise Problem(404, "This account no longer exists. Sign in again.")
    return {"demo_mode": True} | dict(row)


@router.get("/my-reports")
def my_reports(who: Who, database: Db) -> dict[str, Any]:
    allow(who, "citizen")
    with database.as_caller(who) as conn:
        rows = conn.execute(
            """select r.public_ref, r.category, r.created_at, m.name as moh_name,
                      coalesce(c.status, 'NEW') as status
               from demo.reports r
               left join demo.clusters c on c.id = r.cluster_id
               left join demo.moh_areas m on m.id = r.moh_id
               where r.reporter_id = demo.uid()
               order by r.created_at desc limit 100"""
        ).fetchall()
    return {"demo_mode": True, "reports": rows}


@router.get("/triage")
def triage(who: Who, database: Db, show: Literal["open", "all"] = "open") -> dict[str, Any]:
    """Clusters of reports, oldest unchecked first, with their escalation level."""
    allow(who, "moh_officer", "rdhs", "admin")
    with database.as_caller(who) as conn:
        rows = conn.execute(
            """select c.id, c.moh_id, m.name as moh_name, c.category, c.status,
                      c.first_reported_at,
                      extract(epoch from now() - c.first_reported_at) / 3600 as age_hours,
                      count(r.id) filter (where r.duplicate_of is null) as reports,
                      count(r.id) filter (where r.duplicate_of is not null) as repeated_photos,
                      count(r.photo) as photos, c.near_school,
                      st_x(st_centroid(st_collect(r.geom))) as lng,
                      st_y(st_centroid(st_collect(r.geom))) as lat,
                      t.id as task_id, t.due_at, t.status as task_status,
                      u.display_name as phi_name
               from demo.clusters c
               join demo.moh_areas m on m.id = c.moh_id
               left join demo.reports r on r.cluster_id = c.id
               left join demo.tasks t on t.cluster_id = c.id
               left join demo.users u on u.id = t.assigned_phi
               where %(all)s or c.status in ('NEW', 'VERIFIED', 'TASKED')
               group by c.id, m.name, t.id, u.display_name
               order by c.status <> 'NEW', c.status <> 'VERIFIED', c.first_reported_at
               limit 300""",
            {"all": show == "all"},
        ).fetchall()
    clusters = [
        r
        | {
            "age_hours": round(float(r["age_hours"]), 1),
            "sla": sla_level(r["status"], float(r["age_hours"])),
        }
        for r in rows
    ]
    return {"demo_mode": True, "clusters": clusters}


@router.get("/phis")
def phis(who: Who, database: Db) -> dict[str, Any]:
    """The PHIs an officer may give work to."""
    allow(who, "moh_officer", "admin")
    with database.as_caller(who) as conn:
        rows = conn.execute(
            """select id, display_name, moh_id from demo.users
               where app_role = 'phi' order by moh_id, display_name"""
        ).fetchall()
    return {"demo_mode": True, "phis": rows}


class Review(BaseModel):
    decision: Literal["VERIFIED", "REJECTED"]


@router.post("/clusters/{cluster_id}/review")
def review(cluster_id: uuid.UUID, body: Review, who: Who, database: Db) -> dict[str, Any]:
    """The officer has looked: a real breeding site, or nothing to do."""
    allow(who, "moh_officer", "admin")
    with database.as_caller(who) as conn:
        row = conn.execute(
            "select status from demo.clusters where id = %s for update", [cluster_id]
        ).fetchone()
        if row is None:
            raise Problem(404, "No such cluster in your area.")
        if row["status"] != "NEW":
            raise Problem(409, f"The cluster is already {row['status']}.")
        conn.execute(
            "update demo.clusters set status = %s where id = %s", [body.decision, cluster_id]
        )
    return {"demo_mode": True, "cluster_id": str(cluster_id), "status": body.decision}


@router.get("/clusters/{cluster_id}/photos")
def cluster_photos(cluster_id: uuid.UUID, who: Who, database: Db) -> dict[str, Any]:
    """The photos of one site, as stored: without hidden data, faces and plates blurred."""
    allow(who, "moh_officer", "rdhs", "admin")
    with database.as_caller(who) as conn:
        rows = conn.execute(
            """select r.public_ref, r.created_at, r.photo, o.public_ref as copy_of
               from demo.reports r left join demo.reports o on o.id = r.duplicate_of
               where r.cluster_id = %s and r.photo is not null
               order by r.created_at limit 20""",
            [cluster_id],
        ).fetchall()
    return {
        "demo_mode": True,
        "photos": [
            {
                "public_ref": r["public_ref"],
                "created_at": r["created_at"],
                "copy_of": r["copy_of"],
                "src": "data:image/jpeg;base64," + base64.b64encode(r["photo"]).decode(),
            }
            for r in rows
        ],
    }


@router.get("/tasks")
def tasks(who: Who, database: Db) -> dict[str, Any]:
    """A PHI's own tasks (an officer sees their area's), open ones first."""
    allow(who, "phi", "moh_officer", "admin")
    with database.as_caller(who) as conn:
        rows = conn.execute(
            """select t.id, t.priority, t.due_at, t.status, t.created_at, c.category,
                      m.name as moh_name, count(r.id) as reports,
                      st_x(st_centroid(st_collect(r.geom))) as lng,
                      st_y(st_centroid(st_collect(r.geom))) as lat,
                      (select max(i.inspected_at) from demo.inspections i
                       where i.task_id = t.id) as inspected_at
               from demo.tasks t
               join demo.clusters c on c.id = t.cluster_id
               join demo.moh_areas m on m.id = t.moh_id
               left join demo.reports r on r.cluster_id = t.cluster_id
               where %(own)s is false or t.assigned_phi = demo.uid()
               group by t.id, c.category, m.name
               order by t.status <> 'ASSIGNED', t.due_at
               limit 200""",
            {"own": who.role == "phi"},
        ).fetchall()
    return {"demo_mode": True, "tasks": rows}


@router.get("/uploads")
def uploads(who: Who, database: Db) -> dict[str, Any]:
    allow(who, "moh_officer", "admin")
    with database.as_caller(who) as conn:
        rows = conn.execute(
            """select u.document_id, u.sha256, u.reporting_week, u.file_name, u.status,
                      u.created_at, length(u.content) as size_bytes,
                      (select r.decision from demo.upload_reviews r
                       where r.document_id = u.document_id order by r.id desc limit 1) as decision
               from demo.uploads u order by u.created_at desc limit 100"""
        ).fetchall()
    return {"demo_mode": True, "uploads": rows}


@router.get("/audit")
def audit(who: Who, database: Db) -> dict[str, Any]:
    allow(who, "admin")
    with database.as_caller(who) as conn:
        rows = conn.execute(
            """select a.at, a.action, a.target, u.display_name as actor
               from demo.audit_log a left join demo.users u on u.id = a.actor
               order by a.id desc limit 100"""
        ).fetchall()
    return {"demo_mode": True, "events": rows}


@router.get("/ifrc")
def ifrc_panel(who: Who, database: Db) -> dict[str, Any]:
    """IFRC's early-action triggers, on reported cases and on EPI-NET's forecast."""
    allow(who, "moh_officer", "rdhs", "admin")
    with database.as_caller(who) as conn:
        issued_row = conn.execute("select max(issued) as issued from demo.forecasts").fetchone()
        issued = issued_row["issued"] if issued_row else None
        if issued is None:
            raise Problem(404, "No forecast has been loaded.")
        newest = conn.execute(
            """select o.week_end, sum(o.cases) as cases, count(o.cases) as reported
               from demo.official_weeks o
               where o.issued = %(issued)s
                 and o.week_end = (select max(week_end) from demo.official_weeks
                                   where issued = %(issued)s)
               group by o.week_end""",
            {"issued": issued},
        ).fetchone()
        national_forecast = conn.execute(
            """select step, week_end, sum(cases[4])::float8 as cases, count(*) as districts
               from demo.forecasts where issued = %s group by step, week_end order by step""",
            [issued],
        ).fetchall()
        rows = conn.execute(
            """select d.code, d.name_en, f.step, f.week_end, f.cases, f.ifrc_line, f.ifrc_chance,
                      o.week_end as seen_week_end, o.cases as seen_cases, o.ifrc_line as seen_line
               from demo.districts d
               join demo.forecasts f on f.district_code = d.code and f.issued = %(issued)s
               left join lateral (
                   select week_end, cases, ifrc_line from demo.official_weeks
                   where district_code = d.code and issued = %(issued)s
                   order by week_end desc limit 1) o on true
               where d.name_en = any(%(targets)s) or d.code = %(mine)s
               order by d.name_en = any(%(targets)s) desc, d.name_en, f.step""",
            {
                "issued": issued,
                "targets": list(ifrc.TARGET_DISTRICTS),
                "mine": who.district_code,
            },
        ).fetchall()

    districts: dict[str, dict[str, Any]] = {}
    for r in rows:
        entry = districts.setdefault(
            r["code"],
            {
                "code": r["code"],
                "name": r["name_en"],
                "target": r["name_en"] in ifrc.TARGET_DISTRICTS,
                "mine": r["code"] == who.district_code,
                "reported": None
                if r["seen_week_end"] is None
                else {
                    "week_end": r["seen_week_end"],
                    "cases": r["seen_cases"],
                    "line": _num(r["seen_line"]),
                    "met": None
                    if r["seen_cases"] is None or r["seen_line"] is None
                    else r["seen_cases"] > float(r["seen_line"]),
                },
                "forecast": [],
            },
        )
        entry["forecast"].append(
            {
                "step": r["step"],
                "week_end": r["week_end"],
                "cases": [float(r["cases"][1]), float(r["cases"][3]), float(r["cases"][5])],
                "line": _num(r["ifrc_line"]),
                "chance": _num(r["ifrc_chance"]),
            }
        )
    for entry in districts.values():
        entry["first_likely"] = ifrc.first_likely(entry["forecast"])

    national_reported = None
    if newest is not None:
        cases = int(newest["cases"] or 0)
        national_reported = {
            "week_end": newest["week_end"],
            "cases": cases,
            "complete": newest["reported"] == ifrc.DISTRICTS,
            "applies": ifrc.eligible(newest["week_end"]),
            "met": ifrc.eligible(newest["week_end"]) and cases > ifrc.NATIONAL_CASES,
        }
    return {
        "demo_mode": True,
        "provenance": "[FORECAST] real public forecast; IFRC rules from the protocol",
        "protocol": ifrc.PROTOCOL,
        "triggers": ifrc.TRIGGERS,
        "issued": issued,
        "national": {
            "line": ifrc.NATIONAL_CASES,
            "months": list(ifrc.NATIONAL_MONTHS),
            "reported": national_reported,
            "forecast": [
                {
                    "step": f["step"],
                    "week_end": f["week_end"],
                    "cases": round(f["cases"]),  # sum of central forecasts: a rough guide
                    "complete": f["districts"] == ifrc.DISTRICTS,
                    "applies": ifrc.eligible(f["week_end"]),
                    "likely": ifrc.eligible(f["week_end"]) and f["cases"] > ifrc.NATIONAL_CASES,
                }
                for f in national_forecast
            ],
        },
        "districts": list(districts.values()),
    }


def _num(value: Any) -> float | None:
    return None if value is None else float(value)

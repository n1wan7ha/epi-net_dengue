"""The Track B demo API: seven endpoints for six roles, on mock data.

Every request passes the demo gate first: the demo's Basic-Auth password (a browser at
the viva) or a mock user's signed token (the Android app). Then the database, through
row-level security, decides what that caller may see and change.
"""

import hashlib
import secrets
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

import jwt
from fastapi import FastAPI, File, Form, Path, Query, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg import errors as pg_errors
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from epinet_api import auth, basemap, captcha, errors, photos, reads
from epinet_api.auth import ANON, Caller
from epinet_api.config import Settings
from epinet_api.db import Database
from epinet_api.deps import Db, Who, allow, ip
from epinet_api.errors import Problem
from epinet_api.limits import Limiter

NOTICE = "DEMO - NOT FOR OPERATIONAL USE. MOCK DATA."
OPEN_PATHS = {"/healthz"}
MAX_PDF_BYTES = 20 * 1024 * 1024
Category = Literal["container", "tyre", "drain", "construction", "other"]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    report_limit = Limiter(settings.reports_per_hour)
    lookup_limit = Limiter(settings.lookups_per_hour)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.db = Database(settings.database_url)
        yield
        app.state.db.close()

    app = FastAPI(
        title="EPI-NET Track B demo API",
        description=NOTICE,
        version="0.1.0",
        lifespan=lifespan,
    )
    errors.install(app)

    @app.middleware("http")
    async def gate(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        refused = None if request.url.path in OPEN_PATHS else check(request)
        response = refused or await call_next(request)
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        response.headers["X-Demo-Notice"] = NOTICE
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    def check(request: Request) -> Response | None:
        """None when the caller may go on; otherwise the 401 to send."""
        kind, _, value = request.headers.get("authorization", "").partition(" ")
        if kind.lower() == "bearer":
            try:
                request.state.caller = auth.read(settings, value)
            except jwt.InvalidTokenError:
                return errors.response(
                    401,
                    "The token is not valid or has expired. Sign in again.",
                    request.url.path,
                    {"WWW-Authenticate": 'Bearer error="invalid_token"'},
                )
            return None
        if kind.lower() == "basic" and auth.gate_open(settings, value):
            return None
        return errors.response(
            401,
            "This demo needs its password.",
            request.url.path,
            {"WWW-Authenticate": 'Basic realm="EPI-NET demo", charset="UTF-8"'},
        )

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict[str, bool]:
        return {"ok": True}

    @app.get("/")
    def root() -> dict[str, Any]:
        return {"name": "EPI-NET Track B demo API", "demo_mode": True, "notice": NOTICE}

    # Sign-in for mock accounts (not one of the seven endpoints) ---------------------------

    class SignIn(BaseModel):
        username: str = Field(max_length=64)
        password: str = Field(max_length=128)

    @app.get("/api/v1/demo/captcha")
    def captcha_settings() -> dict[str, Any]:
        """What the report form needs to show the person check (none: the check is off)."""
        on = settings.captcha_secret is not None and settings.captcha_site_key is not None
        return {"demo_mode": True, "site_key": settings.captcha_site_key if on else None}

    @app.post("/api/v1/demo/token")
    def sign_in(body: SignIn, database: Db) -> dict[str, Any]:
        if not auth.same(body.password, settings.user_password):
            raise Problem(401, "Wrong user name or password.")
        with database.as_caller(ANON) as conn:
            row = conn.execute("select * from demo.demo_account(%s)", [body.username]).fetchone()
        if row is None:
            raise Problem(401, "Wrong user name or password.")
        signed_in = Caller(
            str(row["app_role"]),
            str(row["id"]),
            row["moh_id"] and str(row["moh_id"]),
            row["district_code"] and str(row["district_code"]),
        )
        return {
            "demo_mode": True,
            "access_token": auth.issue(settings, signed_in),
            "token_type": "bearer",
            "expires_in": settings.token_minutes * 60,
            "role": signed_in.role,
        }

    # 1. Forecasts ----------------------------------------------------------------------------

    @app.get("/api/v1/forecasts")
    def forecasts(
        who: Who,
        database: Db,
        district_id: Annotated[str, Query(pattern=r"^LKA\.\d{3}\.\d{3}$")],
    ) -> dict[str, Any]:
        with database.as_caller(who) as conn:
            rows = conn.execute(
                """select f.*, d.name_en, x.expected, x.predicted, x.groups, x.filled
                   from demo.forecasts f
                   join demo.districts d on d.code = f.district_code
                   left join demo.forecast_drivers x using (district_code, issued, step)
                   where f.district_code = %s
                     and f.issued = (select max(issued) from demo.forecasts)
                   order by f.step""",
                [district_id],
            ).fetchall()
        if not rows:
            raise Problem(404, "No forecast for this district.")
        first = rows[0]
        return {
            "demo_mode": True,
            "provenance": "[FORECAST]",
            "district_id": district_id,
            "district": first["name_en"],
            "issued": first["issued"],
            "series": [
                {
                    "step": r["step"],
                    "week_start": r["week_start"],
                    "week_end": r["week_end"],
                    "cases": [float(v) for v in r["cases"]],
                    "outbreak_chance": r["outbreak_chance"] and float(r["outbreak_chance"]),
                    "usual": r["usual"] and float(r["usual"]),
                    # What pushed this forecast up or down (SHAP), on the log scale.
                    "drivers": None
                    if r["groups"] is None
                    else {
                        "expected": r["expected"],
                        "predicted": r["predicted"],
                        "groups": r["groups"],
                        "filled": r["filled"],
                    },
                }
                for r in rows
            ],
        }

    # 2. Map tiles ----------------------------------------------------------------------------

    @app.get("/api/v1/tiles/{z}/{x}/{y}.mvt")
    def tiles(
        who: Who,
        database: Db,
        z: Annotated[int, Path(ge=0, le=16)],
        x: Annotated[int, Path(ge=0)],
        y: Annotated[int, Path(ge=0)],
        layer: Literal["district_risk", "public_grid_500m"] = "district_risk",
        step: Annotated[int, Query(ge=1, le=7)] = 3,
    ) -> Response:
        if x >= 2**z or y >= 2**z:
            raise Problem(404, "No such tile.")
        with database.as_caller(who) as conn:
            if layer == "public_grid_500m":
                row = conn.execute("select demo.public_grid_tile(%s, %s, %s) as t", [z, x, y])
            else:
                row = conn.execute(
                    """with env as (select st_tileenvelope(%(z)s, %(x)s, %(y)s) as e),
                       f as (select district_code, outbreak_chance::float8 as outbreak_chance
                             from demo.forecasts
                             where issued = (select max(issued) from demo.forecasts)
                               and step = %(step)s),
                       mvt as (
                         select d.code, d.name_en, f.outbreak_chance,
                                st_asmvtgeom(st_transform(d.geom, 3857), env.e) as geom
                         from demo.districts d join f on f.district_code = d.code, env
                         where st_transform(d.geom, 3857) && env.e)
                       select coalesce((select st_asmvt(mvt.*, 'district_risk') from mvt),
                                       ''::bytea) as t""",
                    {"z": z, "x": x, "y": y, "step": step},
                )
            tile = row.fetchone()
        assert tile is not None
        return Response(
            bytes(tile["t"]),
            media_type="application/vnd.mapbox-vector-tile",
            headers={"Cache-Control": "private, max-age=300"},
        )

    # 3. A breeding-site report from the public ------------------------------------------------

    @app.post("/api/v1/reports")
    async def submit_report(
        request: Request,
        who: Who,
        database: Db,
        lat: Annotated[float, Form(ge=5.9, le=9.9)],
        lng: Annotated[float, Form(ge=79.5, le=81.9)],
        category: Annotated[Category, Form()],
        consent_pdpa: Annotated[bool, Form()],
        client_uuid: Annotated[uuid.UUID, Form()],
        description: Annotated[str | None, Form(max_length=500)] = None,
        photo: Annotated[UploadFile | None, File()] = None,
        captcha_token: Annotated[str | None, Form(max_length=captcha.MAX_TOKEN)] = None,
    ) -> JSONResponse:
        if who.role not in ("anon", "citizen"):
            raise Problem(403, "Only members of the public report breeding sites.")
        if not consent_pdpa:
            raise Problem(422, "Consent is needed to store the report.")
        if not report_limit.allow(ip(request)):
            raise Problem(429, "Too many reports from this address. Try again later.")
        if who.role == "anon" and settings.captcha_secret and settings.captcha_site_key:
            try:
                person = await run_in_threadpool(
                    captcha.verify, settings.captcha_secret, captcha_token or ""
                )
            except captcha.CaptchaUnavailable as exc:
                raise Problem(503, "The person check could not be reached. Try again.") from exc
            if not person:
                raise Problem(403, "The person check did not pass. Tick it again, then send.")
        cleaned = None
        if photo is not None:
            data = await photo.read(photos.MAX_BYTES + 1)
            try:
                cleaned = await run_in_threadpool(photos.clean, data)
            except photos.PhotoError as exc:
                raise Problem(422, str(exc)) from exc
        token = "tkn_" + secrets.token_urlsafe(16)  # 128 bits

        def record() -> dict[str, Any] | None:
            with database.as_caller(who) as conn:
                return conn.execute(
                    "select * from demo.submit_report(%s, %s, %s, %s, %s, %s, %s, %s)",
                    [
                        category,
                        lng,
                        lat,
                        _hash(token),
                        client_uuid,
                        cleaned and cleaned.jpeg,
                        cleaned and cleaned.phash,
                        description,
                    ],
                ).fetchone()

        row = await run_in_threadpool(record)
        assert row is not None
        duplicate = bool(row["duplicate"])
        return JSONResponse(
            {
                "demo_mode": True,
                "public_ref": row["public_ref"],
                # Shown once. A repeat of the same submission cannot show it again.
                "private_token": None if duplicate else token,
                "duplicate": duplicate,
                "cluster_id": row["cluster_id"] and str(row["cluster_id"]),
                "routed_moh_id": row["moh_id"],
                "needs_manual_moh_confirm": row["moh_id"] is None,
                # Faces and number plates blurred in the photo before it was stored.
                "photo_blurred": cleaned.blurred if cleaned else None,
            },
            status_code=200 if duplicate else 201,
        )

    # 4. Report tracking ----------------------------------------------------------------------

    class Lookup(BaseModel):
        public_ref: str = Field(pattern=r"^RPT-\d{8}-\d{4,}$")
        private_token: str | None = Field(default=None, max_length=64)

    @app.post("/api/v1/report-tracking/lookup")
    def lookup(request: Request, body: Lookup, who: Who, database: Db) -> dict[str, Any]:
        if who.role not in ("anon", "citizen"):
            raise Problem(403, "Report tracking is for the people who reported.")
        if not lookup_limit.allow(ip(request)):
            raise Problem(429, "Too many lookups from this address. Try again later.")
        token_hash = _hash(body.private_token) if body.private_token else None
        with database.as_caller(who) as conn:
            row = conn.execute(
                "select * from demo.lookup_report(%s, %s)", [body.public_ref, token_hash]
            ).fetchone()
        if row is None:
            raise Problem(404, "No report matches this reference and token.")
        return {"demo_mode": True} | {k: v for k, v in row.items()}

    # 5. MOH officer turns a cluster of reports into a PHI task ---------------------------------

    class NewTask(BaseModel):
        assigned_phi_id: uuid.UUID
        # None: HIGH_NEAR_SCHOOL for a site within 200 m of a school, else ROUTINE
        priority: Literal["ROUTINE", "HIGH", "HIGH_NEAR_SCHOOL"] | None = None
        due_hours: int = Field(default=48, ge=1, le=168)

    @app.post("/api/v1/reports/{cluster_id}/convert-to-task", status_code=201)
    def convert_to_task(
        cluster_id: uuid.UUID, body: NewTask, who: Who, database: Db
    ) -> dict[str, Any]:
        allow(who, "moh_officer", "admin")
        with database.as_caller(who) as conn:
            cluster = conn.execute(
                "select id, moh_id, status, near_school from demo.clusters"
                " where id = %s for update",
                [cluster_id],
            ).fetchone()
            if cluster is None:
                raise Problem(404, "No such cluster in your area.")
            if cluster["status"] not in ("NEW", "VERIFIED"):
                raise Problem(409, f"The cluster is already {cluster['status']}.")
            phi = conn.execute(
                "select 1 from demo.users where id = %s and app_role = 'phi' and moh_id = %s",
                [body.assigned_phi_id, cluster["moh_id"]],
            ).fetchone()
            if phi is None:
                raise Problem(422, "Assign a PHI who works in this MOH area.")
            due = datetime.now(UTC) + timedelta(hours=body.due_hours)
            task = conn.execute(
                """insert into demo.tasks
                       (cluster_id, moh_id, assigned_phi, priority, due_at, created_by)
                   values (%s, %s, %s, %s, %s, %s) returning id, status, due_at, priority""",
                [
                    cluster_id,
                    cluster["moh_id"],
                    body.assigned_phi_id,
                    body.priority
                    or ("HIGH_NEAR_SCHOOL" if cluster["near_school"] is not None else "ROUTINE"),
                    due,
                    who.user_id,
                ],
            ).fetchone()
            conn.execute("update demo.clusters set status = 'TASKED' where id = %s", [cluster_id])
        assert task is not None
        return {
            "demo_mode": True,
            "task_id": str(task["id"]),
            "priority": task["priority"],
            "status": task["status"],
            "sla_deadline": task["due_at"],
        }

    # 6. PHI phone sends inspections recorded offline -------------------------------------------

    class Inspection(BaseModel):
        client_mutation_uuid: uuid.UUID
        task_id: uuid.UUID
        inspected_at: datetime
        larvicide_bti_g: float = Field(default=0, ge=0, le=10_000)
        wet_containers: int = Field(ge=0, le=10_000)
        positive_containers: int = Field(ge=0, le=10_000)
        action_notes: str | None = Field(default=None, max_length=500)

    class Sync(BaseModel):
        mutations: list[Inspection] = Field(max_length=200)

    @app.post("/api/v1/inspections/sync")
    def sync(body: Sync, who: Who, database: Db) -> dict[str, Any]:
        allow(who, "phi")
        acknowledged: list[str] = []
        conflicts: list[dict[str, str]] = []
        latest = datetime.now(UTC) + timedelta(minutes=10)
        with database.as_caller(who) as conn:
            for m in body.mutations:
                key = str(m.client_mutation_uuid)
                if m.inspected_at.tzinfo is None or m.inspected_at > latest:
                    conflicts.append({"client_mutation_uuid": key, "reason": "bad time"})
                    continue
                try:
                    with conn.transaction():  # a savepoint: one bad record keeps the rest
                        conn.execute(
                            """insert into demo.inspections
                                 (client_mutation_uuid, task_id, phi_id, inspected_at,
                                  larvicide_bti_g, wet_containers, positive_containers,
                                  action_notes)
                               values (%s, %s, %s, %s, %s, %s, %s, %s)
                               on conflict (client_mutation_uuid) do nothing""",
                            [
                                m.client_mutation_uuid,
                                m.task_id,
                                who.user_id,
                                m.inspected_at,
                                m.larvicide_bti_g,
                                m.wet_containers,
                                m.positive_containers,
                                m.action_notes,
                            ],
                        )
                except pg_errors.InsufficientPrivilege:
                    conflicts.append({"client_mutation_uuid": key, "reason": "not your task"})
                    continue
                except pg_errors.CheckViolation:
                    conflicts.append({"client_mutation_uuid": key, "reason": "invalid values"})
                    continue
                stored = conn.execute(
                    "select task_id from demo.inspections where client_mutation_uuid = %s",
                    [m.client_mutation_uuid],
                ).fetchone()
                if stored is not None and stored["task_id"] == m.task_id:
                    acknowledged.append(key)  # new, or already received: either way, kept once
                else:
                    conflicts.append({"client_mutation_uuid": key, "reason": "uuid already used"})
        return {"demo_mode": True, "acknowledged_uuids": acknowledged, "conflicts": conflicts}

    # 7. Staff upload a bulletin PDF by hand ----------------------------------------------------

    @app.post("/api/v1/admin/ingest/upload", status_code=202)
    async def upload(
        who: Who,
        database: Db,
        pdf_file: Annotated[UploadFile, File()],
        reporting_week: Annotated[str, Form(pattern=r"^\d{4}-W\d{2}$")],
    ) -> dict[str, Any]:
        allow(who, "admin", "moh_officer")
        content = await pdf_file.read(MAX_PDF_BYTES + 1)
        if len(content) > MAX_PDF_BYTES:
            raise Problem(413, "The PDF is larger than 20 MB.")
        if not content.startswith(b"%PDF-"):
            raise Problem(422, "The file is not a PDF.")
        digest = hashlib.sha256(content).hexdigest()
        name = (pdf_file.filename or "upload.pdf")[:200]

        def store() -> tuple[dict[str, Any], bool]:
            with database.as_caller(who) as conn:
                row = conn.execute(
                    """insert into demo.uploads
                           (sha256, reporting_week, file_name, content, uploaded_by)
                       values (%s, %s, %s, %s, %s)
                       on conflict (sha256) do nothing
                       returning document_id, status""",
                    [digest, reporting_week, name, content, who.user_id],
                ).fetchone()
                if row is not None:
                    return row, False
                row = conn.execute(
                    "select document_id, status from demo.uploads where sha256 = %s", [digest]
                ).fetchone()
                if row is None:
                    raise Problem(409, "Someone else has already uploaded this file.")
                return row, True

        row, duplicate = await run_in_threadpool(store)
        return {
            "demo_mode": True,
            "document_id": str(row["document_id"]),
            "sha256": digest,
            "pipeline_job_id": str(row["document_id"]),
            "status": row["status"],
            "duplicate": duplicate,
        }

    app.include_router(reads.router)
    app.include_router(basemap.routes(settings))

    # The demo screens, behind the same gate as the API. html=True serves index.html
    # for a folder, so /demo/report/ shows report/index.html.
    if settings.web_dir:
        app.mount("/demo", StaticFiles(directory=settings.web_dir, html=True), name="demo")

    return app


def _hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()

"""The model registry: which model is the champion, and may a challenger replace it (FR7).

The rules are in the database (migration 007), so skipping the API does not skip them. A
challenger needs a WIS no worse than the champion's, an 80% range that holds 75% to 85% of
the outcomes, no bulletin waiting for a decision, and an administrator's signature.
Promoting changes this demo registry only, never the live forecast.
"""

import json
from pathlib import Path
from typing import Annotated, Any

import psycopg
from fastapi import APIRouter
from psycopg import errors as pg_errors
from pydantic import BaseModel, Field, StringConstraints

from epinet_api.deps import Db, Who, allow
from epinet_api.errors import Problem

router = APIRouter(prefix="/api/v1")

FILE = Path(__file__).resolve().parents[2] / "registry" / "models.json"


def load(conn: psycopg.Connection[Any], path: Path = FILE) -> int:
    """Register the versions in the file. The champion stays as it is if there is one."""
    content = json.loads(path.read_text(encoding="utf-8"))
    window = (content["first_week_end"], content["last_week_end"])
    with conn.transaction():
        for position, v in enumerate(content["versions"]):
            conn.execute(
                """insert into demo.model_versions
                       (id, position, name, about, first_week_end, last_week_end, wis, wis_by_h,
                        wis_by_week, coverage_80, mae)
                   values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                   on conflict (id) do update set
                       position = excluded.position, name = excluded.name, about = excluded.about,
                       first_week_end = excluded.first_week_end,
                       last_week_end = excluded.last_week_end, wis = excluded.wis,
                       wis_by_h = excluded.wis_by_h, wis_by_week = excluded.wis_by_week,
                       coverage_80 = excluded.coverage_80, mae = excluded.mae""",
                [
                    v["id"],
                    position,
                    v["name"],
                    v["about"],
                    *window,
                    v["wis"],
                    v["wis_by_h"],
                    v["wis_by_week"],
                    v["coverage_80"],
                    v["mae"],
                ],
            )
        conn.execute(
            """insert into demo.model_events (model_id, action, note)
               select %s, 'REGISTERED', 'The main model of the locked analysis plan.'
               where not exists (select 1 from demo.model_events)""",
            [content["champion"]],
        )
    return len(content["versions"])


@router.get("/models")
def models(who: Who, database: Db) -> dict[str, Any]:
    """Every version with its scores and checks, and who changed the champion when."""
    allow(who, "admin")
    with database.as_caller(who) as conn:
        found = conn.execute(
            """select m.*, m.id = demo.champion() as champion, g.wis_ok, g.coverage_ok, g.data_ok,
                      exists (select 1 from demo.model_events e where e.model_id = m.id)
                          as was_champion
               from demo.model_versions m left join demo.model_gate() g on g.model_id = m.id
               order by m.position"""
        ).fetchall()
        events = conn.execute(
            """select e.model_id, e.previous_id, e.action, e.note, e.at, u.display_name as actor
               from demo.model_events e left join demo.users u on u.id = e.actor
               order by e.id desc limit 50"""
        ).fetchall()
        waiting = conn.execute("select demo.open_bulletins() as n").fetchone()
    champion = next((m for m in found if m["champion"]), None)
    if champion is None:
        raise Problem(404, "No models are registered. Run epinet-api load-models.")
    best = champion["wis_by_week"]
    versions = []
    for m in found:
        weeks = m["wis_by_week"]
        better = sum(a < b for a, b in zip(weeks, best, strict=True))
        versions.append(
            {k: v for k, v in m.items() if k not in ("wis_by_week", "position")}
            | {"weeks": len(weeks), "weeks_better": better}
        )
    return {
        "demo_mode": True,
        "champion": champion["id"],
        "open_bulletins": waiting["n"] if waiting else 0,
        "versions": versions,
        "events": events,
    }


class Change(BaseModel):
    seen_champion: str = Field(max_length=60)
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    rollback: bool = False


@router.post("/models/{model_id}/champion", status_code=201)
def change(model_id: str, body: Change, who: Who, database: Db) -> dict[str, Any]:
    """Promote a challenger, or go back to an earlier champion."""
    allow(who, "admin")
    try:
        with database.as_caller(who) as conn:
            conn.execute(
                "select demo.change_champion(%s, %s, %s, %s)",
                [model_id, body.seen_champion, body.note, body.rollback],
            )
    except (pg_errors.CheckViolation, pg_errors.SerializationFailure) as error:
        raise Problem(409, error.diag.message_primary or "The change was refused.") from None
    return {"demo_mode": True, "champion": model_id}

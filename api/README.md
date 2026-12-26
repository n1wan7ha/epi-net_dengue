# EPI-NET Track B demo API

**DEMO - NOT FOR OPERATIONAL USE. MOCK DATA.** This shows how health staff could work with EPI-NET. Every person, MOH area, report, task and inspection here is made up. Only the district boundaries and the forecasts are real public data. Design: [decision 0009](../docs/decisions/0009-track-b-demo-backend.md).

## Run it

You need Docker and [uv](https://docs.astral.sh/uv/).

```bash
cd api
cp .env.example .env            # then put long random values in it
docker compose --env-file .env up -d db
uv sync
uv run --env-file .env epinet-api migrate
uv run --env-file .env epinet-api seed            # replace all mock data
# in Docker: MSYS_NO_PATHCONV=1 docker compose --env-file .env exec api epinet-api seed --districts /app/data/districts.geojson
uv run --env-file .env epinet-api load-forecasts ../site/latest.json   # from the live-forecasts branch
uv run --env-file .env epinet-api basemap         # offline map for the phone app (about 70 MB)
uv run --env-file .env epinet-api water           # only after a new map: remakes mock/water.geojson (needs Docker)
uv run --env-file .env epinet-api serve           # http://127.0.0.1:8000/docs
uv run --env-file .env pytest
```

Or run the API in Docker too: `docker compose --env-file .env up -d --build`, then run `seed` and `load-forecasts` as above.

With Docker, the eight demo screens ([demo-web](../demo-web/README.md)) are at http://127.0.0.1:8000/demo/.

Every request needs the demo password (HTTP Basic-Auth, `DEMO_GATE_USER` and `DEMO_GATE_PASSWORD`) or a mock user's token. Every response carries `X-Robots-Tag: noindex, nofollow`.

## Roles and accounts

All mock accounts share `DEMO_USER_PASSWORD`. Sign in with `POST /api/v1/demo/token`.

| Role | Example account | May |
|---|---|---|
| `anon` | (no token) | read forecasts and the map, report a site, track a report with its token |
| `citizen` | `citizen.1` | the same, and see their own reports |
| `phi` | `phi.colombo.1a` | see their own tasks, send inspections |
| `moh_officer` | `moh.colombo.1` | see their MOH area's reports, give tasks to its PHIs, upload a bulletin |
| `rdhs` | `rdhs.colombo` | read every MOH area in the district |
| `admin` | `admin` | everything, and the audit log |

Districts are named as on the public site (`moh.nuwara-eliya.2`). Each has three mock MOH areas, `-M1` to `-M3`.

Mock reports are placed on land. `mock/water.geojson` holds lakes, lagoons, reservoirs over 10 hectares and the sea inside the district shapes, taken from OpenStreetMap (© OpenStreetMap contributors, ODbL). The seed leaves out that water plus about 30 m of shore.

## The seven endpoints

| # | Endpoint | Roles |
|---|---|---|
| 1 | `GET /api/v1/forecasts?district_id=LKA.001.001` | all |
| 2 | `GET /api/v1/tiles/{z}/{x}/{y}.mvt?layer=district_risk\|public_grid_500m` | all |
| 3 | `POST /api/v1/reports` (form: lat, lng, category, consent_pdpa, client_uuid, photo) | anon, citizen |
| 4 | `POST /api/v1/report-tracking/lookup` (JSON: public_ref, private_token) | anon, citizen |
| 5 | `POST /api/v1/reports/{cluster_id}/convert-to-task` | moh_officer, admin |
| 6 | `POST /api/v1/inspections/sync` | phi |
| 7 | `POST /api/v1/admin/ingest/upload` (form: pdf_file, reporting_week) | moh_officer, admin |

Also, for the phone app's offline map: `GET /api/v1/basemap` (size, SHA-256, build date) and `GET /api/v1/basemap/sri-lanka.pmtiles` (the file; Range requests resume a broken download). Both are behind the gate.

`tests/test_access.py` calls every endpoint as every role: 42 checks. `tests/test_rows.py` checks the row rules, including with the API skipped.

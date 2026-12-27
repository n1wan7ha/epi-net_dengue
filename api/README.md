# EPI-NET Track B demo API

**DEMO - NOT FOR OPERATIONAL USE. MOCK DATA.** This shows how health staff could work with EPI-NET. Every person, MOH area, report, task and inspection here is made up. Only the district boundaries, the forecasts and the model scores are real. Design: [decision 0009](../docs/decisions/0009-track-b-demo-backend.md).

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
uv run --env-file .env epinet-api load-forecasts ../site/latest.json   # from the live-forecasts branch; also loads drivers.json beside it
uv run --env-file .env epinet-api load-models     # after registry/models.json changes (seed also does it)
uv run --env-file .env epinet-api basemap         # offline map for the phone app (about 70 MB)
uv run --env-file .env epinet-api water           # only after a new map: remakes mock/water.geojson (needs Docker)
uv run --env-file .env epinet-api schools         # only to refresh mock/schools.geojson (one Overpass query)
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

## Demo tools

What happens to a report from the public before an officer sees it:

- **Person check.** A report without an account needs a Cloudflare Turnstile token (`captcha_token`); signed-in citizens skip it. `.env.example` holds Cloudflare's public test keys, which always pass. Leave `DEMO_TURNSTILE_SITE_KEY` and `DEMO_TURNSTILE_SECRET` empty to turn the check off (no network, or the tests). `GET /api/v1/demo/captcha` tells the form which site key to use. The visitor's IP address is not sent to Cloudflare.
- **Photo.** Re-encoded without hidden data (EXIF), at most 1600 px. Faces (front and side) and number plates are blurred with OpenCV's Haar detectors. They miss some faces and many Sri Lankan plates (the plate detector was trained on Russian plates), so the form asks people not to photograph people or vehicles. The answer says how many were blurred.
- **Same photo sent again.** A 64-bit perceptual hash (pHash) of the stored photo is kept. A report within 50 m, within 7 days, of the same kind and with a photo at least 0.85 similar (at most 9 of 64 bits different) is marked as a copy (`duplicate_of`). It stays in the site's cluster but is not counted as another person. A different photo of the same site is not a copy.
- **School within 200 m.** `mock/schools.geojson` has 5,052 schools from OpenStreetMap (© OpenStreetMap contributors, ODbL), as points; Sri Lanka has about 10,000 government schools, so many are missing. A site with a school within 200 m keeps its name (`near_school`), and a task made from it is `HIGH_NEAR_SCHOOL` unless the officer picks another priority. A fifth of the mock hotspots are put beside a real school, so the demo shows the flag.

MOH officers see a site's photos with `GET /api/v1/clusters/{cluster_id}/photos` (their area only).

Health staff (officers, RDHS, admin) also get `GET /api/v1/ifrc`: the Red Cross dengue early-action protocol's triggers (IFRC sEAP2024LK01) checked on the newest reported week and on the forecast, for its five target districts and the caller's own. See decision 0009.

## The bulletin check

An uploaded Weekly Dengue Update is read at once, with the pipeline's own reader (`epinet`, a path dependency on `../pipeline`). It uses the PDF's text, or Tesseract OCR if the text cannot be used. The upload's status is `READ` (every column adds up to its printed total and the week matches), `NEEDS_REVIEW` (with the reasons) or `FAILED` (the file is kept, no numbers).

- `GET /api/v1/uploads/{document_id}`: the 156 numbers, the totals and the decisions so far.
- `GET /api/v1/uploads/{document_id}/page`: page 1 as a picture, and where each row was read.
- `POST /api/v1/uploads/{document_id}/review` (admin; JSON: decision `APPROVED` or `FLAGGED`, note, flags): every decision is a new row and goes into the audit log. The numbers are never changed.

Officers see their own uploads, the admin sees all. OCR outside Docker needs [Tesseract](https://github.com/tesseract-ocr/tesseract) on the PATH, or its path in `TESSERACT`.

## The model registry

One model is the champion; the others are challengers. `registry/models.json` holds their real scores for the 52 weeks to 26 December 2025 (`epinet model-registry` in `pipeline/` makes it from the saved backtests). `seed` and `load-models` register them.

- `GET /api/v1/models` (admin): scores, checks and history.
- `POST /api/v1/models/{model_id}/champion` (admin; JSON: seen_champion, note, rollback): promote a challenger, or go back to an earlier champion.

The database applies the gate: WIS no higher than the champion's, 80% range coverage from 75% to 85%, and no bulletin waiting for a decision. **Promoting changes the demo's registry only, never the live forecast.**

## The seven endpoints

| # | Endpoint | Roles |
|---|---|---|
| 1 | `GET /api/v1/forecasts?district_id=LKA.001.001` | all |
| 2 | `GET /api/v1/tiles/{z}/{x}/{y}.mvt?layer=district_risk\|public_grid_500m` | all |
| 3 | `POST /api/v1/reports` (form: lat, lng, category, consent_pdpa, client_uuid, photo, captcha_token) | anon, citizen |
| 4 | `POST /api/v1/report-tracking/lookup` (JSON: public_ref, private_token) | anon, citizen |
| 5 | `POST /api/v1/reports/{cluster_id}/convert-to-task` | moh_officer, admin |
| 6 | `POST /api/v1/inspections/sync` | phi |
| 7 | `POST /api/v1/admin/ingest/upload` (form: pdf_file, reporting_week) | moh_officer, admin |

Also, for the phone app's offline map: `GET /api/v1/basemap` (size, SHA-256, build date) and `GET /api/v1/basemap/sri-lanka.pmtiles` (the file; Range requests resume a broken download). Both are behind the gate.

`tests/test_access.py` calls every endpoint as every role: 42 checks. `tests/test_rows.py` checks the row rules, including with the API skipped.

# 9. How the Track B demo backend is built

Date: 26 December 2026. Status: accepted.

## Context

Track B shows how health staff could use EPI-NET: citizens report breeding sites, MOH officers sort the reports and send a Public Health Inspector (PHI), the PHI records the inspection on a phone (offline if needed), and an administrator checks bulletin readings. The Contextual Report asks for:

- mock data only, behind HTTP Basic-Auth, `noindex`, and a "DEMO - NOT FOR OPERATIONAL USE" watermark;
- six roles enforced by PostgreSQL row-level security (RLS), tested on seven endpoints: 42 checks;
- a FastAPI backend with PostGIS.

It must run at the viva with no internet, and it must never be mistaken for a real service.

## Decision

**One FastAPI service and one PostGIS database, both in Docker** (`api/compose.yaml`). The same SQL migrations can be loaded into the Supabase project for an online copy later.

**The six roles** are `anon` (a member of the public who has not signed in), `citizen`, `phi`, `moh_officer`, `rdhs` (the district epidemiologist, who reads the whole district) and `admin`.

**The database enforces access, not only the API.** The API logs in as `epinet_api`, a role that can read nothing by itself. In each transaction it switches to `demo_anon` or `demo_user` and sets `request.jwt.claims`, as Supabase does. RLS policies then read the role, user, MOH area and district from the claims. Tests show that the database refuses another area's data even when the API's own checks are skipped. A few things need wider sight than the caller has, such as routing a report to its MOH area or looking a report up by its token. These are `SECURITY DEFINER` functions that check the caller's role themselves.

**Sign-in is the demo's own.** Mock accounts get short-lived HS256 tokens from `POST /api/v1/demo/token`, with the same claim shape as Supabase. This avoids creating 254 Supabase Auth users and keeps the demo working offline. Every request also needs the demo's Basic-Auth password or a valid token.

**The data is made up**, except the districts (public boundaries) and the forecasts (the real public forecast file). Real MOH boundaries are not public, so each district is cut into three made-up MOH areas. Every operational row has `is_mock_demo = true`, enforced by a check constraint. The mock data is dated relative to today, so the demo always shows fresh and overdue work.

**Privacy rules from the report that are built now:**

- photos are re-encoded, so no EXIF (place, phone, time) is kept;
- tracking tokens are stored only as SHA-256 hashes and are sent in the request body, never the URL;
- a wrong token and a missing reference give the same 404;
- the public 500 m grid shows only cells with at least 5 reports.

## Not built yet, or changed

| Report says | Here | Why |
|---|---|---|
| Supabase Auth JWKS | Own HS256 tokens, same claims | Offline viva; no real users exist |
| PgBouncer session mode | Direct connection | One small server; `SET LOCAL` works either way |
| Face and number-plate blurring | Built 27 Dec (addendum below) | |
| Duplicate detection by photo similarity (pHash) | Built 27 Dec: marks copies, does not split clusters | |
| Turnstile CAPTCHA | Built 27 Dec, with Cloudflare's test keys | |
| School within 200 m | Built 27 Dec, OpenStreetMap school points | |
| PostgreSQL 16, PostGIS 3.4 | 17 and 3.5 in Docker (Supabase has 17 and 3.3) | Current versions; nothing used is newer than 3.3 |

## Consequences

- `cd api && uv run --env-file .env pytest` runs the 42 access checks and the row tests against a fresh database. CI runs them on every pull request.
- The web screens (watermarked), Android app and admin bulletin console build on these endpoints.
- If the demo is put online, it must keep the Basic-Auth gate, and its database must be separate from anything real.

## Addendum, 26 December 2026: the screens

The eight screens are a second, small Next.js app (`demo-web/`), exported as plain files and served by the API at `/demo/`. Pages and API are then one address behind one password, and the Docker image holds both. The public site stays on Vercel and never links to the demo. Not yet on the screens: the SHAP driver panel, the IFRC comparison panel, reading uploaded bulletins with the side-by-side check, and model promotion. They are later Track B work.


## Addendum, 26 December 2026: the PHI Android app

`android/` is a Kotlin and Jetpack Compose app (minimum Android 8.0, API 26) for the PHI role only. An inspection is saved on the phone first, in an outbox table, with a uuid made at that moment. WorkManager sends the outbox to `POST /api/v1/inspections/sync` whenever a network is there, also after the app was closed. A record leaves the outbox only when the server names its uuid as received or refused, so a dropped connection means it is sent again with the same uuid, and the server keeps one row per uuid.

- The Room database is encrypted with SQLCipher. Its 32-byte key is random, sealed with an AES-256-GCM key that stays in the Android Keystore. The sign-in token is sealed the same way. Passwords are never stored.
- Backup and phone-to-phone transfer are off (`allowBackup`, and `dataExtractionRules` for Android 12+).
- Plain HTTP is allowed only to 127.0.0.1 (a phone over USB with `adb reverse tcp:8000 tcp:8000`) and 10.0.2.2 (the emulator). The API stays bound to the laptop; it is never opened to the Wi-Fi.
- The token lasts 60 minutes. When it has ended, records wait on the phone until the PHI signs in again.
- Release builds block screenshots (`FLAG_SECURE`); debug builds allow them for testing and figures.

Test: `SyncerTest` runs 100 seeded runs of 40 records against a fake server that drops the connection before and after storing and answers 503. On 26 December: 493 faults, 127 of them after the server stored the records; 0 lost, 0 stored twice. On the emulator (Android 17): saved in airplane mode, app closed, network back, the record reached the server within 10 seconds and closed the task; the database file and its log hold no readable text.

Not yet: the same airplane-mode test on the owner's Note 10+ phone, and the Sinhala and Tamil text.

## Addendum, 26 December 2026: the offline map

The report asks for offline MapLibre tiles of at most 150 MB. The map is one PMTiles file: Sri Lanka at zoom 0-14, cut from a Protomaps daily build of OpenStreetMap by `epinet-api basemap`. It was 70 MB on 26 December 2026; zoom 15 would be 176 MB, over the limit. MapLibre enlarges zoom-14 tiles beyond that, which is enough to find a house.

- The API serves the file and its SHA-256 behind the demo gate. The phone downloads it once (Wi-Fi advised), resumes with HTTP Range after a break, checks free space first, and keeps the file only if the SHA-256 matches.
- MapLibre Android reads it straight from the phone's storage. The style is built in the app, and the font for place names is bundled, so nothing on the map needs a network.
- We chose this over MapLibre's own offline regions because those download tiles from a tile server one by one. The OpenStreetMap tile servers do not allow that kind of bulk download, and one file is simpler to check and to delete.
- Licences: OpenStreetMap data is ODbL (attribution on the map); the Noto Sans font is under the SIL Open Font License. The file is not in git or in the Docker image.

Checked on the emulator in airplane mode: streets with names, buildings and villages around the Kurunegala mock tasks, and tapping a task point opens its form. Found on the way: mock reports are scattered inside official district shapes, which include water, so some could sit in a lagoon or reservoir. (This first named Kilinochchi; a later check showed those points are on land, 3.8 km from mapped water. See the next addendum.)

## Addendum, 26 December 2026: mock reports on land

A check against OpenStreetMap water found 17 of 393 mock reports, and 6 PHI tasks, in water: in Jaffna, Matale, Nuwara Eliya and Trincomalee. The district shapes include lagoons, reservoirs and a little sea, and the seed drew random points anywhere inside them.

- `epinet-api water` reads the water layer of the offline map at zoom 10 with GDAL 3.13.4 (a Docker image pinned by digest). PostGIS merges the pieces (the tiles cut every lake at tile edges), keeps the part inside the districts, drops water under 10 hectares and simplifies edges to about 30 m. The result is `api/mock/water.geojson`: 2,721 water bodies, 1.4 MB, ODbL with attribution in the file. It is committed so the seed and CI never need the 70 MB map.
- The seed takes that water, widened by about 30 m, out of each mock MOH area before drawing report spots. Reports are moved up to 25 m from their spot, so they stay on land.
- After the change: 0 of 384 reports in water (`tests/test_mock.py` checks this on every run). The seed still takes about 3 seconds.
- Limit: tanks smaller than 10 hectares, and water OpenStreetMap does not have, are not taken out.

## Addendum, 27 December 2026: the demo tools

Four checks on public reports, all in `api/` (see its README, "Demo tools"):

- **Person check:** Cloudflare Turnstile on reports without an account. The demo ships Cloudflare's public test keys, which always pass, so no account is needed; empty keys turn it off for offline use and the tests. We chose Turnstile over a self-made puzzle because it is what the report names, and over reCAPTCHA because it asks for no personal data. The visitor's IP is not sent.
- **Blurring:** OpenCV 4 Haar cascades (OpenCV 5 no longer ships them, so the version is held below 5). They run in about 0.3 s per photo with no model download. They are weak on turned faces and on Sri Lankan plates, so the form asks people not to photograph people or vehicles, and staff are told blurring can miss some. A stronger detector (for example a small neural face detector) would need a model file; it was left out to keep the demo simple.
- **Repeated photo:** the report's fourth signal (pHash similarity of at least 0.85) marks a copy of an earlier photo instead of deciding the cluster. Two different photos of one drain are still one site; the same picture sent twice is not counted as two people.
- **Schools:** 5,052 OpenStreetMap school points (committed, ODbL). OpenStreetMap has about half of Sri Lanka's roughly 10,000 government schools, and areas are reduced to their centre, so the flag misses some schools and the edges of large grounds. Real deployment would use the Ministry of Education's school list.

## Addendum, 27 December 2026: the forecast driver panel

The officer's forecast panel now shows what pushed the real forecast up or down: SHAP values of the main model, summed by input group (own cases, neighbours' cases, rain, temperature, humidity, population density, time of year), for each forecast week. `epinet drivers` makes them from the live forecast file, after each new forecast, into `site/drivers.json` on the live-forecasts branch, and `epinet-api load-forecasts` loads that file with the forecast.

To explain the forecast that was really published, `epinet drivers` refits the forest exactly as the live run had it: same data as known then, same refit date (the live replay refits every 4 weeks, so usually 3 weeks before the issue) and the same seed. It refuses to write the file unless the refitted forest's median is one of the published quantiles. Calibration moves only the ranges, but when it narrows the 50% range past the median, the quantiles are re-sorted, so the median can sit in a neighbouring place.

Inputs not yet published at the issue time (the newest ERA5-Land week, about 9 days late) were filled with the training median, as in the live run. Their groups are marked, because their part then says little about this week. SHAP explains the model, not the causes of dengue; the panel says so. Nothing here compares a forecast with what happened, so it does not touch the sealed hold-out.

## Addendum, 27 December 2026: the IFRC comparison panel

The officer dashboard sets the Red Cross early-action protocol for dengue beside EPI-NET: IFRC (2025) *Sri Lanka: Simplified Early Action Protocol - Dengue*, sEAP2024LK01, Operation MDRLK022, approved 3 June 2025 for 2 years, CHF 219,999, five districts (Colombo, Gampaha, Kalutara, Kandy, Jaffna). Its triggers (page 8):

| Trigger | Panel |
|---|---|
| Readiness: Department of Meteorology forecasts average rain over 100 mm in the Western Province | Listed, not checked: EPI-NET does not collect rainfall forecasts |
| Early action: national weekly caseload over 1,500 in May, June, July, December or January | Reported: the newest bulletin week, all 25 districts. Forecast: sum of the district central forecasts, a rough guide only, because ranges cannot be added |
| Early action: a target district's caseload over 1.5 times its average | Reported: newest bulletin week against the line. Forecast: chance of passing the line in each of the 7 forecast weeks, and the first week where it is 50% or more |

The protocol does not define "average". We read it as the analysis plan's second outbreak rule (1.5 times the mean of the same weeks in earlier years, at least 5 cases), so the panel and the reported outbreak results use one definition. `epinet site-data` adds `ifrc_line` and `ifrc_chance` to each forecast week and `ifrc_newest_line` to each district; the old app ignores them. A week belongs to the month its last day is in.

The protocol's triggers use reported counts, which come about 6 days after a week ends; EPI-NET's chances cover the next 7 weeks. In the 2026 bulletins up to the week ending 13 December, 18 of the 19 weeks in eligible months had over 1,500 cases (the other: 1,479 in the week ending 3 May; sums of the 25 district counts in `site/latest.json`). So the national line says little this year; the district line separates districts better. The panel compares rules; it does not score whether either was right, so it does not touch the sealed hold-out.

## Addendum, 27 December 2026: the bulletin check

An administrator sees page 1 of an uploaded bulletin beside the numbers read from it (FR7).

- **One reader.** The API uses the pipeline's `read_weekly`, so the demo reads a bulletin exactly as the real data build does. The API therefore depends on `../pipeline` (built into its image), and the image also holds Tesseract for PDFs whose text cannot be used.
- **What a person is asked to look at.** Each of the six columns is added and compared with its printed total. A column that does not add up, a week that differs from the one entered, or any use of OCR gives `NEEDS_REVIEW`, with the reason in words.
- **Numbers are never edited** (decision 0002). The administrator approves the reading, with a reason if anything was doubtful, or flags the bulletin and single numbers. The database grants no update or delete on the numbers or the decisions; a new decision is a new row, and the newest counts.
- **Nothing here feeds the forecasts.** The bulletins are public documents; the rest of the demo is mock data.

Checked on 27 December with the 51 distinct weekly files in the archive: all 7,956 numbers equal the pipeline's table, and the 12 files marked for review are the 12 on its issue list. One bulletin (week 20) was also turned into a picture-only PDF: OCR misread 5 of 156 numbers with Tesseract 5.5 in the image and 3 with 5.4 on the laptop, all in columns that then did not add up. One file is not a measure of OCR quality (`epinet ocr-benchmark` is), and two mistakes in one column could cancel out, so an OCR reading always needs a person.

## Addendum, 27 December 2026: model promotion

The admin screen shows one champion and its challengers, with real scores, and lets an administrator promote a challenger or go back to an earlier champion (FR7).

- **The gate.** All three checks must pass: mean WIS over h = 1 to 5 no higher than the champion's; the 80% range held 75% to 85% of the outcomes; no bulletin waits for a decision. The fourth condition is the administrator's signature with a reason. The checks and the change are one database function, so skipping the API does not skip them.
- **Going back** needs a reason but not the gate: leaving a bad model must always be possible.
- **The window.** The design asks for the newest 52 weeks. Those are the sealed 2026 hold-out, so the scores use the last 52 development weeks (weeks ending 3 January to 26 December 2025; 51 scored, one has only doubtful values). `epinet model-registry` stops with an error if a sealed week is included. The window can move into 2026 after the final evaluation.
- **It does not choose the real model.** The locked plan allows no choices on development results. Promoting here changes the demo's list only; the live forecast stays `forest-5-third`.

What the gate says about the real models: LightGBM (WIS 0.790) and Chronos-2 (0.770) pass against the forest (0.835). The ensemble (0.782) and the uncalibrated forest (0.834) have a lower WIS but fail on coverage (87.6% and 89.4%): their ranges are too wide. Fine-tuned Chronos-2, SARIMA and seasonal-naive fail both. "No worse" is not a significance test, and one year can favour a model by chance.

With this, all Track B parts named in the Contextual Report's FR7 are built. The same change repairs `seed` inside the Docker image, which could not find its mock files after the bulletin check was added; CI now tests for them.

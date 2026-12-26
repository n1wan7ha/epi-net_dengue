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
| Face and number-plate blurring | Later, or pre-blurred mock photos | DEV_PLAN section 8 lists it as the second thing to cut |
| Duplicate detection by photo similarity (pHash) | Distance (50 m), time (7 days) and category only | DEV_PLAN section 8, cut 3 |
| Turnstile CAPTCHA | With the web screens | Needs the page; rate limits per address are in already |
| School within 200 m | Later | Needs a school list (OpenStreetMap) |
| PostgreSQL 16, PostGIS 3.4 | 17 and 3.5 in Docker (Supabase has 17 and 3.3) | Current versions; nothing used is newer than 3.3 |

## Consequences

- `cd api && uv run --env-file .env pytest` runs the 42 access checks and the row tests against a fresh database. CI runs them on every pull request.
- The web screens (watermarked), Android app and admin bulletin console build on these endpoints.
- If the demo is put online, it must keep the Basic-Auth gate, and its database must be separate from anything real.

## Addendum, 26 December 2026: the screens

The eight screens are a second, small Next.js app (`demo-web/`), exported as plain files and served by the API at `/demo/`. Pages and API are then one address behind one password, and the Docker image holds both. The public site stays on Vercel and never links to the demo. Not yet on the screens: the SHAP driver panel, the IFRC comparison panel, reading uploaded bulletins with the side-by-side check, and model promotion. They are later Track B work.


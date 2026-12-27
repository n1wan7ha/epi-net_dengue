# EPI-NET Track B demo screens

**DEMO - NOT FOR OPERATIONAL USE. MOCK DATA.** The eight screens of the health staff demo, served by the demo API at `/demo/`, behind the demo password. Never deployed to Vercel.

| Screen | For |
|---|---|
| `/demo/` | sign in with a mock account |
| `/demo/report/` | the public: report a breeding site |
| `/demo/track/` | the public: follow a report with its reference and private code |
| `/demo/my-reports/` | citizens with an account |
| `/demo/dashboard/` | MOH officers, RDHS and admin: grouped reports, 48/72/96 h escalation, the district forecast, giving tasks to PHIs |
| `/demo/phi/` | PHIs: their tasks; inspections wait on the device when offline |
| `/demo/admin/` | MOH officers and admin: bulletin upload and side-by-side check; admin: approve or flag, model promotion, audit log |
| `/demo/map/` | everyone: district forecast and the 500 m grid of mock reports (5 or more only) |

Every screen shows the watermark from the root layout, and asks not to be indexed. `npm run check:watermark` checks all eight after a build; CI runs it.

## Build and run

The API's Docker image builds these screens itself (`api/Dockerfile`). To work on them:

```bash
npm ci
npm run build                     # writes out/
cd ../api
# add DEMO_WEB_DIR=../demo-web/out to api/.env, then
uv run --env-file .env epinet-api serve
```

Open http://127.0.0.1:8000/demo/. `npm run dev` alone shows the pages but has no API behind it.

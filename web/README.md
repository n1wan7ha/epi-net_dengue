# EPI-NET public web app (Track A)

A static Next.js site in Sinhala, Tamil and English: the district risk map, forecast charts, safety advice and how the forecast works. It collects no personal data.

- **Data:** the browser loads `site/latest.json` from the `live-forecasts` branch, written each week by `epinet site-data`. If that fails it tries `/data/latest.json`. Set `NEXT_PUBLIC_DATA_URL` to use another copy.
- **Weather banner:** the browser loads `site/alerts.json` from the same branch. A GitHub job (`.github/workflows/dmc-alerts.yml`) runs `epinet dmc-alerts` every 30 minutes: it keeps the Disaster Management Centre's advisories of the last 3 days and links to DMC's own PDFs, unchanged. The banner shows those from the last 24 hours. Set `NEXT_PUBLIC_ALERTS_URL` to use another copy.
- **Hospitals:** `public/data/hospitals.json` comes from OpenStreetMap through `epinet hospitals-build` (run by hand, for example each month). It is under the ODbL (© OpenStreetMap contributors), not Apache-2.0. The visitor's location is used only in the browser to sort the list.
- **Develop:** `npm install`, then `npm run dev` and open http://localhost:3000/en/. For local data, run `uv run epinet site-data --forecast <a live forecast CSV> --out ../web/public/data/latest.json` in `pipeline/`.
- **Build:** `npm run build` writes plain files to `out/`, which any static host can serve.
- **Translations** are in `src/dictionaries/`. Sinhala and Tamil show a notice until a fluent speaker has reviewed them; then set `footer.review` to an empty string.

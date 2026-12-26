# EPI-NET public web app (Track A)

A static Next.js site in Sinhala, Tamil and English: the district risk map, forecast charts, safety advice and how the forecast works. It collects no personal data.

- **Data:** the browser loads `site/latest.json` from the `live-forecasts` branch, written each week by `epinet site-data`. If that fails it tries `/data/latest.json`. Set `NEXT_PUBLIC_DATA_URL` to use another copy.
- **Develop:** `npm install`, then `npm run dev` and open http://localhost:3000/en/. For local data, run `uv run epinet site-data --forecast <a live forecast CSV> --out ../web/public/data/latest.json` in `pipeline/`.
- **Build:** `npm run build` writes plain files to `out/`, which any static host can serve.
- **Translations** are in `src/dictionaries/`. Sinhala and Tamil show a notice until a fluent speaker has reviewed them; then set `footer.review` to an empty string.

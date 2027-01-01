# EPI-NET public web app (Track A)

A static Next.js site in Sinhala, Tamil and English: it answers "what does dengue look like where I am, and what should I do?". It collects no personal data.

| Page | What it is for |
|---|---|
| `/` | Pick a district and one of the next weeks, read the expected level and the numbers, then what to do, the garden checklist, the map and saved places |
| `/fever/` | Danger signs first, then care at home and the hospital finder |
| `/safety/` | The weekly clean-up, with a calendar reminder file made in the browser |
| `/weather/` | Official warnings in force and what to do, each step taken from an official source |
| `/data/` | All the numbers and charts |
| `/method/` | How the forecast works and its limits |

- **Wording:** the four levels compare a district with its own past years. The site never says that a place or a person is safe, because a district forecast cannot know that.
- **Saved choices:** the chosen district, saved places and garden progress stay in the browser's local storage (`src/lib/mine.ts`). The garden starts again each Monday.
- **Shared links:** a link such as `/en/#district=galle&week=2027-01-04` opens that district and week without changing the saved one (`src/lib/view.ts`). The choice is after the `#` on purpose: browsers do not send that part to the host, so a district found from someone's location is not sent either.

- **Data:** the browser loads `site/latest.json` from the `live-forecasts` branch, written each week by `epinet site-data`. If that fails it tries `/data/latest.json`. Set `NEXT_PUBLIC_DATA_URL` to use another copy.
- **Weather warnings:** the browser loads `site/alerts.json` from the same branch. A GitHub job (`.github/workflows/dmc-alerts.yml`) runs `epinet dmc-alerts` (planned every 30 minutes, but GitHub starts it only every few hours; the owner's laptop also starts it every hour it is on): it keeps the Disaster Management Centre's advisories of the last 3 days and links to DMC's own PDFs, unchanged. The banner shows those from the last 24 hours. Set `NEXT_PUBLIC_ALERTS_URL` to use another copy.
- **Why this forecast?** `site/drivers.json` (`epinet drivers`) holds SHAP parts by input group. `src/components/Why.tsx` loads it when a visitor opens that box and shows it only if it belongs to the forecast on the page.
- **Rain and temperature:** `site/weather.json` (`epinet weather-data`) holds the last 26 weeks of ERA5-Land and the 2006 to 2025 average of the same days. The card stays hidden if the file is missing.
- **Hospitals:** `public/data/hospitals.json` comes from OpenStreetMap through `epinet hospitals-build` (run by hand, for example each month). It is under the ODbL (© OpenStreetMap contributors), not Apache-2.0. The visitor's location is used only in the browser to sort the list.
- **App and offline:** `src/app/manifest.ts` lets phones install the site; `public/sw.js` (registered only in production builds) saves the pages, scripts and latest data on the device. Pages and data are fetched fresh when online (with a 4-second limit, then the saved copy), so a weak connection still opens quickly. Raise `VERSION` in `sw.js` to clear the saved pages.
- **Last updated:** a bar on every page shows when the forecast was made, the newest official week, when DMC was last checked and when the next forecast is due, and says when the device is offline.
- **Develop:** `npm install`, then `npm run dev` and open http://localhost:3000/en/. For local data, run `uv run epinet site-data --forecast <a live forecast CSV> --out ../web/public/data/latest.json` in `pipeline/`.
- **Build:** `npm run build`, then `npm run start`. All pages are made in advance. The home page is made again at most once an hour (`src/lib/server.ts`), so its first HTML already holds the newest forecast; if the data cannot be reached, the last good page stays up.
- **Old or missing data:** a note appears above the forecast when the device is offline or the forecast is more than 9 days old (`src/components/Freshness.tsx`). Each data request gives up after 12 seconds, and a "Try again" button is shown if no copy could be loaded.
- **Translations** are in `src/dictionaries/`. Sinhala and Tamil show a notice until a fluent speaker has reviewed them; then set `footer.review` to an empty string.

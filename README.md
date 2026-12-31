# EPI-NET

**Early Predictive Intelligence Network for Spatial Dengue Outbreaks**

Dengue reports in Sri Lanka are published as PDF files after each week ends. EPI-NET aims to turn them into data automatically, combine them with weather data, and forecast cases for all 25 districts up to five weeks ahead, with an honest range of uncertainty.

> **Status: in development.** Weekly forecasts are published at https://epi-net-dengue.vercel.app. EPI-NET is an independent research project. It is not medical advice and not a Ministry of Health product.

## Get the Android app

**[Download EPI-NET Dengue for Android](https://github.com/n1wan7ha/epi-net_dengue/releases/download/app-v0.2.0/EPI-NET-Dengue.apk)** (1.7 MB, Android 8 or newer, free, no account)

The dengue level of your district, a weekly garden checklist, fever advice that works offline, and messages, in Sinhala, Tamil and English. Open the downloaded file and allow your browser to install it. [Details and file check](https://github.com/n1wan7ha/epi-net_dengue/releases/tag/app-v0.2.0). This is the public app; the health officers' app is a demo on mock data and is not offered for download.

## Progress

| Part | Status |
|---|---|
| Archive of official dengue documents | Working |
| Weekly and daily report readers with data checks | Working |
| Automatic collection | Working |
| District table and 2006-2026 case history | Working |
| Climate data for each district from 2006 | Working |
| Forecasting models and evaluation | Working (development results in the [model card](docs/model-card.md)) |
| Public web app in Sinhala, Tamil and English | Live |
| Public Android app | [Version 0.2.0](https://github.com/n1wan7ha/epi-net_dengue/releases/tag/app-v0.2.0) ([android/dengue/](android/dengue/README.md)) |
| Demo tools for health officers, with an offline Android app | Backend, 8 watermarked screens and the offline PHI Android app working ([api/](api/README.md), [demo-web/](demo-web/README.md), [android/](android/README.md), mock data only) |

## How it will work

1. **Collect** official bulletins and weather data, recording when each value became public.
2. **Check** every bulletin against its own totals. Anything doubtful goes to a person.
3. **Forecast** with statistical models, machine learning and time series foundation models, all tested in the same way.
4. **Publish** forecasts with their uncertainty, then score them against what really happened.

## Run it

You need [uv](https://docs.astral.sh/uv/). It installs the right Python version for you.

```bash
cd pipeline
uv sync --extra ocr
uv run epinet ndcu-archive   # download new official documents
uv run epinet ndcu-status    # show what is archived
uv run epinet cases-build    # read reports into checked tables
uv run epinet history-build  # load and check the 2006-2026 history
uv run epinet totals-build   # compare the history with official monthly totals
uv run epinet indices-build  # load El Nino and Indian Ocean indices
uv run epinet features-check # build model inputs and test them for future data
uv run epinet ocr-benchmark  # test OCR on reports we can already read
uv run epinet hand-check-make   # choose bulletin cells for a person to read
uv run epinet hand-check-page   # type the numbers in a browser, bulletin beside them
uv run epinet hand-check-score  # compare their reading with the program's
uv run pytest
```

The rules for testing the forecasts are in the [analysis plan](docs/analysis-plan.md), locked on 23 December 2026. The proof for each statement on the public site is in the [claims table](docs/claims.md).

The hand check is described in [decision 0007](docs/decisions/0007-hand-check-of-bulletin-reading.md).

If the text of a report cannot be read, `cases-build` tries OCR. This needs [Tesseract](https://tesseract-ocr.github.io/tessdoc/Installation.html).

Climate data needs a Google Earth Engine project. Set `EARTHENGINE_PROJECT` in `.env`, then run:

```bash
uv run --extra climate earthengine authenticate   # once
uv run --extra climate --env-file ../.env epinet climate-build
```

New documents are collected about twice a day by a scheduled task and copied to private cloud storage. [A daily check](.github/workflows/watch-collection.yml) raises an alarm if that stops. To use your own storage, create a private Supabase bucket called `ndcu-raw`, copy `.env.example` to `.env`, fill it in, and run:

```bash
uv run --env-file ../.env epinet ndcu-collect   # site to cloud
uv run --env-file ../.env epinet ndcu-pull      # cloud to this computer
```

On Windows, `scripts/schedule-collection.ps1` sets up the scheduled task.

Downloaded files are stored in `data/raw/` and are not part of this repository. `data/manifests/` lists each file with its source address, upload time and SHA-256 hash.

## Layout

```
pipeline/         data collection and forecasting (Python)
notebooks/        model training on Google Colab
data/manifests/   record of every source file
scripts/          setup helpers
docs/decisions/   why important choices were made
```

## Data sources

- [National Dengue Control Unit](https://www.dengue.health.gov.lk/weekly-report/), Ministry of Health, Sri Lanka
- [denguedatahub](https://github.com/thiyangt/denguedatahub) by Thiyanga S. Talagala (GPL-3), for historical weekly cases from the Epidemiology Unit's reports. It is downloaded when needed and not copied here
- [Census of Population and Housing 2024](https://www.statistics.gov.lk/Resource/en/Population/CPH_2024/CPH2024_Final_Eng.pdf), Department of Census and Statistics, Sri Lanka, for district populations
- [Sri Lanka administrative boundaries](https://data.humdata.org/dataset/cod-ab-lka), OCHA (CC BY-IGO), for district codes, neighbours and a simplified map
- [CHIRPS v3](https://doi.org/10.15780/G2JQ0P), Climate Hazards Center, UC Santa Barbara, for rainfall
- [ERA5-Land](https://doi.org/10.24381/cds.e2161bac), Muñoz Sabater (2019), for temperature, humidity and recent rainfall. Generated using Copernicus Climate Change Service information 2026

Source data belongs to its publishers and keeps its own terms.

## Licence

Code: [Apache-2.0](LICENSE). Created by [Niwantha Sithumal](https://github.com/n1wan7ha).

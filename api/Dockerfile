# Built from the repository root: docker build -f api/Dockerfile .

# Stage 1: build the demo screens into plain files.
FROM node:22-slim AS screens
WORKDIR /demo-web
COPY demo-web/package.json demo-web/package-lock.json ./
RUN npm ci
COPY demo-web ./
RUN npm run build

# Stage 2: the API, which also serves those files at /demo/.
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
# Tesseract reads bulletins whose text cannot be used.
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pipeline/pyproject.toml /pipeline/pyproject.toml
COPY pipeline/src /pipeline/src
COPY api/pyproject.toml api/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY api/src ./src
COPY web/public/data/districts.geojson ./data/districts.geojson
COPY api/mock ./mock
COPY api/registry ./registry
RUN uv sync --locked --no-dev
COPY --from=screens /demo-web/out ./demo-web
ENV PATH="/app/.venv/bin:$PATH" DEMO_WEB_DIR=/app/demo-web
RUN useradd --system app
USER app
EXPOSE 8000
# Set up the tables, then serve. Mock data is loaded on demand: epinet-api seed.
CMD ["sh", "-c", "epinet-api migrate && epinet-api serve --host 0.0.0.0 --port 8000"]

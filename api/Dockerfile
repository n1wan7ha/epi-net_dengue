# Built from the repository root: docker build -f api/Dockerfile .
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
WORKDIR /app
COPY api/pyproject.toml api/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY api/src ./src
COPY web/public/data/districts.geojson ./data/districts.geojson
RUN uv sync --locked --no-dev
ENV PATH="/app/.venv/bin:$PATH"
RUN useradd --system app
USER app
EXPOSE 8000
# Set up the tables, then serve. Mock data is loaded on demand: epinet-api seed.
CMD ["sh", "-c", "epinet-api migrate && epinet-api serve --host 0.0.0.0 --port 8000"]

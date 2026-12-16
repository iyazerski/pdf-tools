FROM oven/bun:1.4.5-slim AS frontend
WORKDIR /app/frontend
COPY frontend/ ./
RUN bun run build

FROM python:3.14-slim-trixie AS backend
COPY --from=ghcr.io/astral-sh/uv:0.13.16 /uv /bin/uv
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY backend/src src
RUN uv sync --locked --no-dev --compile-bytecode

FROM python:3.14-slim-trixie
RUN apt-get update \
  && apt-get install -y --no-install-recommends ghostscript qpdf \
  && rm -rf /var/lib/apt/lists/*

WORKDIR /app/backend
COPY --from=backend /app/backend ./
COPY --from=frontend /app/frontend/dist /app/frontend/dist
ENV PATH="/app/backend/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
EXPOSE 8091
USER 10001:10001
CMD ["pdf-tools"]

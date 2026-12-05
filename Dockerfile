FROM ghcr.io/astral-sh/uv:0.12.9 AS uv

# Build stage: resolve the locked environment with uv. Nothing from this stage but /app/.venv ships.
FROM python:3.12-slim AS build
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_NO_PROGRESS=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

# Runtime stage: no uv, no pip, Debian security fixes applied. Trivy in CI blocks fixable HIGH/CRITICAL.
FROM python:3.12-slim
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall -y pip
WORKDIR /app
ENV PYTHONUNBUFFERED=1
COPY --from=build /app/.venv /app/.venv
COPY alembic.ini ./
COPY migrations ./migrations
COPY vifin ./vifin
USER 10001:10001
ENV PATH="/app/.venv/bin:$PATH" GRADIO_ANALYTICS_ENABLED=False HOME=/tmp
EXPOSE 8000
CMD ["uvicorn", "vifin.web:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

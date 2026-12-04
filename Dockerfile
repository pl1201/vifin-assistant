FROM ghcr.io/astral-sh/uv:0.12.9 AS uv
FROM python:3.12-slim
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
ENV PYTHONUNBUFFERED=1 UV_NO_PROGRESS=1
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY alembic.ini ./
COPY migrations ./migrations
COPY vifin ./vifin
USER 10001:10001
ENV PATH="/app/.venv/bin:$PATH" GRADIO_ANALYTICS_ENABLED=False HOME=/tmp
EXPOSE 8000
CMD ["uvicorn", "vifin.web:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

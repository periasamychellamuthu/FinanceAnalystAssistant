# syntax=docker/dockerfile:1

FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080 \
    PYTHONPATH=/app:/app/server

WORKDIR /app/server

RUN pip install --no-cache-dir uv

COPY server/pyproject.toml server/uv.lock ./
ENV UV_HTTP_TIMEOUT=600
RUN uv sync --frozen --no-dev

COPY server/app ./app
COPY config /app/config
COPY utils /app/utils

ENV PATH="/app/server/.venv/bin:${PATH}"

WORKDIR /app

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=3).read()"

CMD ["uvicorn", "app.main:app", "--app-dir", "/app/server", "--host", "0.0.0.0", "--port", "8080"]

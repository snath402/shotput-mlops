FROM node:22-alpine AS frontend-build

WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/workspace/src \
    SHOTPUT_PROJECT_ROOT=/workspace \
    SHOTPUT_FRONTEND_DIST=/workspace/frontend-dist \
    PIP_DEFAULT_TIMEOUT=120 \
    PIP_RETRIES=5

RUN apt-get update \
    && apt-get install -y --no-install-recommends libegl1 libgles2 libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace
COPY pyproject.toml ./
COPY src/ ./src/
RUN pip install --no-cache-dir ".[api]"
COPY scripts/ ./scripts/
COPY --from=frontend-build /frontend/dist ./frontend-dist

RUN groupadd --system app \
    && useradd --system --gid app --home-dir /workspace app \
    && mkdir -p /workspace/data \
    && chown -R app:app /workspace
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:' + __import__('os').environ.get('PORT', '8000') + '/health')"

CMD ["sh", "-c", "uvicorn shotput_mlops.progress_api:app --host 0.0.0.0 --port ${PORT:-8000}"]

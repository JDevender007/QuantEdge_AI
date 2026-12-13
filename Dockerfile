# QuantEdge AI slim runtime image (Phase 13).
# Build:  docker compose build        (or: docker build -t quantedge-ai .)
# Full DL image: docker build --build-arg INSTALL_DL=true -t quantedge-ai:dl .
FROM python:3.12-slim

ARG INSTALL_DL=false

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements-runtime.txt ./
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --timeout=600 --retries=10 -r requirements-runtime.txt setuptools wheel

COPY pyproject.toml README.md ./
COPY src ./src
COPY config ./config
RUN pip install --no-cache-dir --no-deps --no-build-isolation .

RUN --mount=type=cache,target=/root/.cache/pip \
    if [ "$INSTALL_DL" = "true" ]; then \
      pip install --timeout=600 --retries=10 torch transformers \
        --index-url https://download.pytorch.org/whl/cu128 ; \
    fi

RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data /app/reports /app/backups \
    && chown -R appuser:appuser /app
USER appuser

HEALTHCHECK --interval=30s --timeout=30s --retries=3 --start-period=60s \
    CMD python -m quantedge system health || exit 1

CMD ["python", "-m", "quantedge", "system", "health"]

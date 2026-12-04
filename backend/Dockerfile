# Production image of the backend: Django served by gunicorn, the admin's static files
# through whitenoise, and the native Stockfish for the batch analysis.
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app

# Dependencies first (Docker cache), code afterwards.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Engine: the official release where one exists for the platform (Linux x86-64), the
# distribution package otherwise. Before the code, so that a code change keeps this layer.
COPY scripts/fetch_stockfish.py scripts/
RUN python scripts/fetch_stockfish.py \
    || (apt-get update \
        && apt-get install -y --no-install-recommends stockfish \
        && rm -rf /var/lib/apt/lists/* \
        && ln -sf /usr/games/stockfish /usr/local/bin/stockfish)

COPY . .
RUN uv sync --frozen --no-dev && DJANGO_DEBUG=0 .venv/bin/python manage.py collectstatic --noinput

ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
# Threads rather than more processes: the background jobs (sync, analysis) are threads of
# the worker that received the request, and one engine process per worker is enough.
# The long timeout covers the import of a large PGN file, done within the request.
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "2", "--threads", "4", "--timeout", "120", "--access-logfile", "-"]

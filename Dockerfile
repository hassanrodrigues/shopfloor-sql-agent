# Demo image: the agent API and the demo page (demo/app.py), and the seed that loads the data.
# CONTEXT_MODE=full only: the optional "rag" group (fastembed, qdrant-client) is left out.

FROM python:3.12.16-slim-trixie AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
# Only the dependencies: the code runs from /app, it is not installed as a package.
RUN uv sync --locked --no-default-groups --no-install-project

FROM python:3.12.16-slim-trixie
RUN useradd --system --no-create-home app
WORKDIR /app
COPY --from=build /app/.venv .venv
COPY agent agent
COPY config config
COPY knowledge knowledge
COPY demo demo
COPY data data
COPY db/init.sql db/init.sql
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
USER app
EXPOSE 8000
# 1 worker: one agent per process, and the demo answers one free question at a time.
# --no-proxy-headers: the client IP comes from CLIENT_IP_HEADER only (demo/app.py).
CMD ["uvicorn", "demo.app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-proxy-headers"]

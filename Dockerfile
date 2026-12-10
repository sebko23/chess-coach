# CHESS COACH backend -- single-image Docker build.
#
# BBF-28: the backend now runs without the agentZero container.
# This Dockerfile builds an image that boots the gateway on
# 0.0.0.0:18080, with Stockfish installed via apt. New dev workflow:
#
#   cd <repo>
#   docker compose up --build
#   curl -sS http://127.0.0.1:18080/v1/system/health \
#     -H "Authorization: Bearer devtoken123"
#
# The compose file is at the repo root as docker-compose.yml. The
# data directory is bind-mounted to a host directory (default
# ./data) so the SQLite DB and runtime descriptor survive container
# restarts.
#
# BBF-52: the HEALTHCHECK below was fixed (Bearer *** -> Bearer
# devtoken123). The old *** marker was a TODO that was never
# replaced; the healthcheck always 401'd, .State.Health.Status
# never reached "healthy", and any docker-compose healthcheck
# gating broke. The CI smoke workflow had already worked around
# this with a direct curl loop (BBF-38), but `docker compose up`
# users saw a perpetually "unhealthy" backend. Fix is one line.

# ---- build stage: nothing to compile, single-stage is fine ----
# Bookworm (Debian 12) because it has stockfish in apt and matches
# pyproject's python_requires=">=3.11" via python:3.11-slim-bookworm.
FROM python:3.11-slim-bookworm

# ---- system deps ----
# stockfish: the chess engine. Apt's stockfish package puts the
# binary at /usr/games/stockfish; we symlink to /usr/local/bin so
# the gateway's default (services/chess_coach/gateway/app.py:
# stockfish_path = '/usr/local/bin/stockfish') Just Works.
# ca-certificates: lets Python's httpx + openai libraries verify
# TLS chains (otherwise the LLM narration path fails).
# curl: used by the HEALTHCHECK.
# wget: used by the qdrant healthcheck in docker-compose.yml.
# tini: PID 1 that reaps zombies and forwards signals. Critical
# for `docker stop` (sends SIGTERM, must reach uvicorn).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        stockfish \
        ca-certificates \
        curl \
        wget \
        tini \
        poppler-utils \
    && ln -sf /usr/games/stockfish /usr/local/bin/stockfish \
    && rm -rf /var/lib/apt/lists/*

# ---- non-root user ----
# The gateway writes to ${CHESS_COACH_DATA_DIR} (default /data).
# Running as non-root is best practice; we chown the data dir at
# runtime via a volume.
RUN groupadd --system --gid 1000 chesscoach \
    && useradd --system --uid 1000 --gid chesscoach \
        --home-dir /data --shell /sbin/nologin \
        chesscoach \
    && mkdir -p /data && chown -R chesscoach:chesscoach /data

# ---- Python toolchain ----
# We use `uv` (https://github.com/astral-sh/uv) for fast, reproducible
# installs. Pin the version so the image is reproducible.
#
# BBF-sec-03: bump from 0.4.18 to 0.11.28 so the install line below
# can use `uv sync --frozen`. The new pin matches the version used
# by the local dev environment, so local-vs-CI behavior is consistent.
COPY --from=ghcr.io/astral-sh/uv:0.11.28 /uv /uvx /usr/local/bin/

WORKDIR /app

# ---- Python deps ----
# Split the COPY+RUN layers so that source-only changes don't
# re-trigger the full `uv sync` resolver pass. The first layer
# (pyproject + uv.lock) only changes when deps change; the second
# layer (libs/ services/ apps/) changes on every source edit.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project --extra dev

COPY libs/ ./libs/
COPY services/ ./services/
COPY apps/ ./apps/

# FU-45: install the project EDITABLE into the SAME environment that
# already holds the locked dependency set, so the image's versions come
# from `uv.lock` and nothing is re-resolved.
#
# The previous line was `uv pip install --system --no-cache -e .`. That
# install was UNPINNED in the way that matters: without `--no-deps` it
# resolved the project's declared ranges afresh against PyPI instead of
# replaying the lock. MEASURED (2026-12-09, the image's platform): 69
# packages resolved NEWER than the version `uv.lock` pins, 40 the same,
# and none older -- among them `openai` 2.51.0 -> 3.66.0 and
# `huggingface-hub` 1.26.0 -> 2.6.0, plus a second HTTP stack
# (`httpx2`/`httpcore2`) that nothing in the project declares. The image
# shipped whatever was newest on the day it was built.
#
# `--no-deps` is NOT the fix: it would install the project into the
# SYSTEM python while the locked set stayed in /app/.venv, so the
# gateway would run with no fastapi and no uvicorn at all.
#
# The fix is the lockfile path, twice:
#   * `uv pip install --no-deps --python /app/.venv/bin/python -e .`
#     installs the project into the venv that already holds the locked
#     set, WITHOUT resolving any dependency -- `--no-deps` here is
#     correct precisely because the dependencies are already locked
#     and installed, and are NOT re-resolved;
#   * `/app/.venv/bin` goes FIRST on PATH, so `CMD
#     ["chess-coach-gateway"]` resolves to the venv's console script,
#     whose interpreter is the venv's -- the same environment that
#     holds the locked set. That is the invariant the `--system` install
#     broke: the entry point used to run against the re-resolved set.
#
# `--no-deps` resolves exactly ONE package -- the project itself,
# measured ("Resolved 1 package") -- so no range is ever re-resolved.
RUN uv pip install --no-cache --no-deps --python /app/.venv/bin/python -e .

# FU-45: the project environment's bin goes FIRST on PATH, so the
# console script resolves to the venv's interpreter. The same shape the
# test image already uses (scripts/dev/Dockerfile.fu20-test).
ENV PATH="/app/.venv/bin:${PATH}"

# BBF-86.7: build-time corpus selection is coupled to the runtime
# environment below, so packaged and selected corpora cannot drift by default.
ARG NARRATIVE_VERSION=v2
ARG ARCHETYPE_VERSION=v0

# BBF-86.7: copy the selected narrative gold corpus into the image.
# NARRATIVE_VERSION selects both the copied path and the runtime corpus.
# Without this COPY, narrative grounding degrades to an empty index
# with a startup warning.
COPY tests/gold/narrative/${NARRATIVE_VERSION}/ /app/tests/gold/narrative/${NARRATIVE_VERSION}/

# BBF-86.7: copy the selected archetype gold corpus into the image.
# ARCHETYPE_VERSION selects both the copied path and the runtime corpus.
# The kNN classifier loads this corpus when the archetype metric is
# requested. Without this COPY, that request would FileNotFoundError.
COPY tests/gold/archetypes/${ARCHETYPE_VERSION}/ /app/tests/gold/archetypes/${ARCHETYPE_VERSION}/

# ---- runtime config ----
ENV CHESS_COACH_HOST=0.0.0.0 \
    CHESS_COACH_PORT=18080 \
    CHESS_COACH_DATA_DIR=/data \
    CHESS_COACH_NARRATIVE_GOLD_VERSION=${NARRATIVE_VERSION} \
    CHESS_COACH_ARCHETYPE_GOLD_VERSION=${ARCHETYPE_VERSION} \
    CHESS_COACH_BACKEND_TOKEN=devtoken123 \
    CHESS_COACH_MAX_WORKERS=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

USER chesscoach:chesscoach
WORKDIR /data

EXPOSE 18080

# tini as PID 1. Forwards SIGTERM/SIGINT to the gateway, reaps
# zombies, exits with the right code. Without tini, `docker stop`
# takes 10 seconds (the default SIGTERM grace period) because
# uvicorn doesn't get the signal.
ENTRYPOINT ["/usr/bin/tini", "--"]
# The entry point script is chess-coach-gateway, installed by the
# editable install above (see [project.scripts] in pyproject.toml).
# FU-45: it resolves to /app/.venv/bin/chess-coach-gateway, because
# /app/.venv/bin is first on PATH -- so it runs on the venv's
# interpreter, in the environment holding the locked dependency set.
CMD ["chess-coach-gateway"]

# Healthcheck: requires the dev token. `curl` is in the apt deps
# above. The gateway's /v1/system/health endpoint requires bearer
# auth, so we set Authorization: Bearer devtoken123 (matching
# CHESS_COACH_BACKEND_TOKEN). BBF-52 fixed this from the previous
# Bearer *** placeholder.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -fsS http://127.0.0.1:18080/v1/system/health \
        -H "Authorization: Bearer devtoken123" || exit 1
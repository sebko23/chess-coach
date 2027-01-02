"""``/v1/system/*`` endpoints.

- ``GET /v1/system/info``   - protocol/backend version + capabilities (§4)
- ``GET /v1/system/health`` - rolled-up component health (§4)

Both require bearer auth per protocol §2; the gateway holds the active token.
"""
from __future__ import annotations

import os
import sqlite3
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Annotated, cast
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, Request

from chess_coach.protocol_types import (
    HealthCheck,
    HealthCheckComponent,
    SystemInfo,
)

from ..auth import require_bearer
from ..route_guard import route_guard

#: Signature of the callback that reports the in-process GroundingIndex
#: entry count. Returns ``None`` when the pipeline has not been
#: initialised yet (e.g. very early health probes). BBF-86.6.
GroundingSizeFn = Callable[[], int | None]

#: Components that report a FEATURE state, not a service fault: a missing
#: optional OpenRouter key and an ephemeral in-memory Qdrant are both
#: supported configurations (engine-only narration, no vector KB). They
#: are listed in ``components`` so the GUI can show a setup pill, but they
#: do not flip the overall rollup — which stays the worst-of over the
#: components that must work for the gateway to do its job.
_INFORMATIONAL_COMPONENTS = frozenset({"llm", "qdrant", "narration_grounding"})


def _check_storage(sqlite_path: Path) -> tuple[str, str | None]:
    """A real, cheap storage probe: open the DB read-only and SELECT 1.

    Returns ``(status, message)``. A missing file is reported as
    ``degraded`` ("not initialised yet") rather than ``unhealthy`` so a
    fresh data directory does not read as a fault.
    """
    if not sqlite_path.exists():
        return "degraded", "database not initialised yet"
    try:
        conn = sqlite3.connect(
            f"file:{sqlite_path}?mode=ro", uri=True, timeout=1.0
        )
        try:
            conn.execute("SELECT 1").fetchone()
        finally:
            conn.close()
    except sqlite3.Error as exc:
        return "unhealthy", f"database unreadable: {exc}"
    return "ok", None


def _check_engine(pool: object) -> tuple[str, str | None]:
    """``ok`` iff the pool has a live Stockfish slot; otherwise
    ``degraded`` with an actionable message."""
    if pool is None:
        # Mirrors the grounding_size_fn=None convention: an unwired pool
        # means this process never ran the engine init (tests that bypass
        # the lifespan), not that the engine is missing.
        return "ok", None
    try:
        available = bool(pool.is_available("stockfish"))  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001 - a probe must never fail the request
        available = False
    if available:
        return "ok", None
    return "degraded", (
        "Stockfish not available: install a Stockfish binary on PATH or "
        "set CHESS_COACH_STOCKFISH_PATH"
    )


def _llm_key_configured() -> bool:
    """Presence-only check for the OpenRouter key.

    Reads the OS keyring (production path) then the env var (dev path).
    NEVER returns, logs, or embeds the key itself.
    """
    key_from_keyring = False
    try:
        from chess_coach.keychain import get_secret

        key_from_keyring = bool(get_secret("OPENROUTER_API_KEY", dev_fallback=False))
    except Exception:  # noqa: BLE001 - keyring backend may be unavailable
        key_from_keyring = False
    return key_from_keyring or bool(os.environ.get("OPENROUTER_API_KEY"))


def _llm_health(request: Request) -> tuple[str, str | None]:
    """LLM component health from the active profile (presence only, no key)."""
    service = getattr(request.app.state, "llm_settings", None)
    if service is not None:
        try:
            return cast("tuple[str, str | None]", service.health())
        except Exception:  # noqa: BLE001, S110 - a probe must never fail the request
            pass
    configured = _llm_key_configured()
    if configured:
        return "ok", None
    return (
        "degraded",
        "No OpenRouter key set; narration uses engine-only fallback",
    )


def _display_endpoint(qdrant_url: str) -> str:
    """Return a credential-free display form of the configured URL.

    A configured URL may carry ``user:password@`` userinfo. Health
    messages are shown in the UI and may be logged, so the raw URL must
    never be echoed. Only scheme, host, port and path are kept.
    """
    try:
        parts = urlsplit(qdrant_url)
    except ValueError:
        return "configured Qdrant endpoint"
    if not parts.scheme or not parts.hostname:
        return "configured Qdrant endpoint"
    host = parts.hostname
    if ":" in host:  # IPv6 literal
        host = f"[{host}]"
    port = f":{parts.port}" if parts.port else ""
    path = parts.path or ""
    return f"{parts.scheme}://{host}{port}{path}"


async def _check_qdrant(
    qdrant_url: str, api_key: str = ""
) -> tuple[str, str | None]:
    """Live, bounded Qdrant readiness probe.

    ``":memory:"`` is a configuration fact, reported ``degraded``
    (ephemeral store). A configured URL is probed at ``/healthz`` with a
    short timeout: a transport error or a non-2xx response is reported
    ``unhealthy``. Only ``200 <= status < 300`` is healthy — a 304 (or
    any other status) is NOT ready. Messages never contain URL userinfo
    or the API key (PR-B1 blocker 2).
    """
    if qdrant_url == ":memory:":
        return "degraded", (
            "Qdrant is in-memory (ephemeral); the knowledge base resets on restart"
        )
    url = qdrant_url.rstrip("/") + "/healthz"
    display = _display_endpoint(qdrant_url)
    headers = {"api-key": api_key} if api_key else {}
    try:
        async with httpx.AsyncClient(timeout=1.0) as client:
            response = await client.get(url, headers=headers)
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        return "unhealthy", (
            f"Qdrant unreachable at {display}: {type(exc).__name__}"
        )
    if not (200 <= response.status_code < 300):
        return "unhealthy", (
            f"Qdrant at {display} returned HTTP {response.status_code}"
        )
    return "ok", None


def build_system_router(
    *,
    backend_version: str,
    protocol_min: str,
    protocol_max: str,
    capabilities: list[str],
    runtime_info: Mapping[str, str],
    grounding_size_fn: GroundingSizeFn | None = None,
) -> APIRouter:
    """Construct the router. Runtime values are captured at startup time.

    `grounding_size_fn` is the BBF-86.6 hook that lets the health
    endpoint surface a `narration_grounding` component whose status
    reflects whether the GroundingIndex has any entries. Production
    passes a closure that reads `app.state.narration_pipeline._grounding.size`;
    tests pass deterministic values or ``None`` to disable the
    component. When ``None``, the component is omitted (backwards
    compatible with the pre-BBF-86.6 surface).
    """
    router = APIRouter()

    @router.get(
        "/info",
        response_model=SystemInfo,
        summary="Backend identity and protocol-version compatibility.",
    )
    @route_guard
    async def system_info(
        _: Annotated[None, Depends(require_bearer)],
    ) -> SystemInfo:
        return SystemInfo(
            backend_version=backend_version,
            protocol_min=protocol_min,
            protocol_max=protocol_max,
            capabilities=list(capabilities),
            runtime=dict(runtime_info),
        )

    @router.get(
        "/health",
        response_model=HealthCheck,
        summary="Component health rollup.",
    )
    @route_guard
    async def system_health(
        request: Request,
        _: Annotated[None, Depends(require_bearer)],
    ) -> HealthCheck:
        # Phase-1 placeholder: only the gateway component reports for now.
        # Other components will register their own health probes as they land.
        gateway_state = request.app.state.gateway
        settings = gateway_state.settings
        uptime = max(0.0, time.monotonic() - gateway_state.started_at)

        storage_status, storage_message = _check_storage(settings.sqlite_path)
        engine_status, engine_message = _check_engine(
            getattr(request.app.state, "engine_pool", None)
        )
        llm_status, llm_message = _llm_health(request)
        qdrant_status, qdrant_message = await _check_qdrant(
            settings.qdrant_url, settings.qdrant_api_key
        )

        components = [
            HealthCheckComponent(name="gateway", status="ok"),
            HealthCheckComponent(
                name="storage",
                status=storage_status,  # type: ignore[arg-type]
                message=storage_message,
            ),
            HealthCheckComponent(
                name="engine",
                status=engine_status,  # type: ignore[arg-type]
                message=engine_message,
            ),
            HealthCheckComponent(
                name="llm",
                status=llm_status,  # type: ignore[arg-type]
                message=llm_message,
            ),
            HealthCheckComponent(
                name="qdrant",
                status=qdrant_status,  # type: ignore[arg-type]
                message=qdrant_message,
            ),
        ]
        # BBF-86.6: surface a `narration_grounding` component whose
        # status reflects the in-process GroundingIndex entry count.
        # Empty index (corpus missing or empty) yields `degraded` so
        # the silent-failure mode from BBF-86 F2 becomes visible
        # to operators without taking the gateway out of rotation.
        # Load balancers should treat `degraded` as informational.
        if grounding_size_fn is not None:
            grounding_size = grounding_size_fn()
            if grounding_size is None:
                grounding_status: str = "ok"
                grounding_message = None
            elif grounding_size > 0:
                grounding_status = "ok"
                grounding_message = None
            else:
                grounding_status = "degraded"
                grounding_message = (
                    "narrative grounding corpus is empty (0 entries); "
                    "narration will run without FEN-based grounding. "
                    "Check that the corpus is present in the installation "
                    "and that CHESS_COACH_NARRATIVE_GOLD_VERSION names a "
                    "shipped corpus version."
                )
            components.append(
                HealthCheckComponent(
                    name="narration_grounding",
                    status=grounding_status,  # type: ignore[arg-type]
                    message=grounding_message,
                )
            )
        # Rollup: worst-of by severity over the components that must work
        # for the gateway to do its job (informational feature flags are
        # excluded — see _INFORMATIONAL_COMPONENTS).
        order = {"ok": 0, "degraded": 1, "unhealthy": 2}
        rollup_components = [
            c for c in components if c.name not in _INFORMATIONAL_COMPONENTS
        ]
        worst = max(order[c.status] for c in rollup_components) if rollup_components else 0
        rollup = next(s for s, n in order.items() if n == worst)
        return HealthCheck(
            status=rollup,  # type: ignore[arg-type]
            components=components,
            uptime_seconds=uptime,
        )

    return router


__all__ = ["build_system_router"]

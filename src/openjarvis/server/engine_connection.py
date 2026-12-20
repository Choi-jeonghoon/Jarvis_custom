"""Default-engine connection status and reconnect (restart) endpoints.

The inference engine is chosen once at startup and handed to many consumers,
so "reconnecting" to a late local engine (e.g. Ollama) means restarting the
server: ``request_restart`` asks uvicorn to shut down gracefully, and
``openjarvis.server.daemon.run_server`` re-executes the same command.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Request

from openjarvis.core.registry import EngineRegistry
from openjarvis.engine._discovery import _make_engine

logger = logging.getLogger(__name__)

router = APIRouter()


def _default_key(app: Any) -> str:
    config = getattr(app.state, "config", None)
    return getattr(getattr(config, "engine", None), "default", "") or ""


def _is_cloud(key: str) -> bool:
    if not key or not EngineRegistry.contains(key):
        return False
    return bool(getattr(EngineRegistry.get(key), "is_cloud", False))


def _probe_reachable(app: Any) -> bool:
    """Ask a fresh instance of the default engine whether it is up."""
    try:
        probe = getattr(app.state, "engine_probe", None)
        if probe is not None:
            return bool(probe())
        key = _default_key(app)
        if not key or not EngineRegistry.contains(key):
            return False
        return bool(_make_engine(key, app.state.config).health())
    except Exception as exc:
        logger.debug("Default engine probe failed: %s", exc)
        return False


async def connection_status(app: Any) -> dict:
    key = _default_key(app)
    active_keys = getattr(app.state, "active_engine_keys", None) or [
        getattr(app.state, "engine_name", "")
    ]
    reachable = await asyncio.to_thread(_probe_reachable, app)
    return {
        "engine": key,
        "is_cloud": _is_cloud(key),
        "reachable": reachable,
        "active": key in active_keys,
    }


def request_restart(app: Any) -> bool:
    """Ask the running uvicorn server to exit so ``run_server`` re-execs.

    Returns False if a restart is already pending or no server handle exists.
    """
    server = getattr(app.state, "uvicorn_server", None)
    if server is None or getattr(app.state, "restart_requested", False):
        return False
    app.state.restart_requested = True
    server.should_exit = True
    logger.warning("Server restart requested to reconnect the inference engine")
    return True


@router.get("/v1/engine/connection")
async def get_engine_connection(request: Request):
    """Whether the configured default engine is reachable and in use."""
    return await connection_status(request.app)


@router.post("/v1/engine/reconnect")
async def reconnect_engine(request: Request):
    """Restart the server when the default engine is up but not in use."""
    app = request.app
    if getattr(app.state, "restart_requested", False):
        return {"status": "restarting"}
    status = await connection_status(app)
    # Reachability first: an engine wired in at startup that has since quit
    # is not "connected", and restarting would only fall back again.
    if not status["reachable"]:
        return {"status": "unreachable"}
    if status["active"]:
        return {"status": "connected"}
    if getattr(app.state, "uvicorn_server", None) is None:
        return {"status": "unsupported"}
    request_restart(app)
    return {"status": "restarting"}

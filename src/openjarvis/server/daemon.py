"""Register daemon state only after Uvicorn has opened its listening socket."""

from __future__ import annotations

import logging
import os
import socket
import sys
from typing import Any

import uvicorn

from openjarvis.cli.daemon_cmd import clear_server_state, record_server_state

logger = logging.getLogger(__name__)

# Seconds to let in-flight requests finish when restarting to reconnect.
_GRACEFUL_SHUTDOWN_SECONDS = 5


class DaemonServer(uvicorn.Server):
    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets=sockets)
        if not self.started:
            return
        listener = next(
            sock for server in self.servers for sock in (server.sockets or [])
        )
        host, port = listener.getsockname()[:2]
        try:
            record_server_state(os.getpid(), host, port)
        except Exception:
            # A second supervised server must not take over an existing live
            # daemon's entry. Close this listener and its application cleanly.
            await self.shutdown(sockets=sockets)
            raise


def run_server(app: Any, *, host: str, port: int, log_level: str = "info") -> None:
    server = DaemonServer(
        uvicorn.Config(
            app,
            host=host,
            port=port,
            log_level=log_level,
            timeout_graceful_shutdown=_GRACEFUL_SHUTDOWN_SECONDS,
        )
    )
    # Lets /v1/engine/reconnect ask this server to exit and be re-executed.
    app.state.uvicorn_server = server
    try:
        server.run()
    finally:
        # Includes startup failure: remove a parent-created pending entry, but
        # never an entry belonging to a different server process.
        clear_server_state(os.getpid())
    if getattr(app.state, "restart_requested", False):
        # Same PID, same command: under Docker the container stays up, and
        # startup re-runs engine discovery from scratch.
        logger.warning("Re-executing server to reconnect the inference engine")
        sys.stdout.flush()
        sys.stderr.flush()
        os.execv(sys.executable, list(sys.orig_argv))

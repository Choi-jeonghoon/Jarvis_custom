"""Engine connection status / reconnect endpoints and the restart hook."""

from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from openjarvis.core.config import JarvisConfig  # noqa: E402
from openjarvis.server import daemon  # noqa: E402
from openjarvis.server.engine_connection import (  # noqa: E402
    request_restart,
    router,
)


def _app(*, reachable, active_keys, server=True) -> FastAPI:
    app = FastAPI()
    app.include_router(router)
    cfg = JarvisConfig()
    cfg.engine.default = "ollama"
    app.state.config = cfg
    app.state.engine_name = "multi"
    app.state.active_engine_keys = active_keys
    if callable(reachable):
        app.state.engine_probe = reachable
    else:
        app.state.engine_probe = lambda: reachable
    if server:
        app.state.uvicorn_server = SimpleNamespace(should_exit=False)
    return app


def test_status_connected() -> None:
    app = _app(reachable=True, active_keys=["ollama", "cloud"])
    data = TestClient(app).get("/v1/engine/connection").json()
    assert data == {
        "engine": "ollama",
        "is_cloud": False,
        "reachable": True,
        "active": True,
    }


def test_status_fallback_engine_in_use() -> None:
    app = _app(reachable=True, active_keys=["nim", "cloud"])
    data = TestClient(app).get("/v1/engine/connection").json()
    assert data["reachable"] is True
    assert data["active"] is False


def test_status_probe_exception_is_unreachable() -> None:
    def boom() -> bool:
        raise RuntimeError("refused")

    app = _app(reachable=boom, active_keys=["nim"])
    resp = TestClient(app).get("/v1/engine/connection")
    assert resp.status_code == 200
    assert resp.json()["reachable"] is False


def test_reconnect_when_connected_does_not_restart() -> None:
    app = _app(reachable=True, active_keys=["ollama"])
    resp = TestClient(app).post("/v1/engine/reconnect")
    assert resp.json() == {"status": "connected"}
    assert app.state.uvicorn_server.should_exit is False


def test_reconnect_when_unreachable_does_not_restart() -> None:
    app = _app(reachable=False, active_keys=["nim"])
    resp = TestClient(app).post("/v1/engine/reconnect")
    assert resp.json() == {"status": "unreachable"}
    assert app.state.uvicorn_server.should_exit is False


def test_reconnect_restarts_when_reachable_but_inactive() -> None:
    app = _app(reachable=True, active_keys=["nim"])
    resp = TestClient(app).post("/v1/engine/reconnect")
    assert resp.json() == {"status": "restarting"}
    assert app.state.uvicorn_server.should_exit is True
    assert app.state.restart_requested is True


def test_reconnect_twice_schedules_once() -> None:
    app = _app(reachable=True, active_keys=["nim"])
    client = TestClient(app)
    assert client.post("/v1/engine/reconnect").json() == {"status": "restarting"}
    assert client.post("/v1/engine/reconnect").json() == {"status": "restarting"}
    app2 = _app(reachable=True, active_keys=["nim"])
    assert request_restart(app2) is True
    assert request_restart(app2) is False


def test_reconnect_without_server_handle_is_unsupported() -> None:
    app = _app(reachable=True, active_keys=["nim"], server=False)
    resp = TestClient(app).post("/v1/engine/reconnect")
    assert resp.json() == {"status": "unsupported"}


def test_run_server_reexecs_when_restart_requested(monkeypatch) -> None:
    app = FastAPI()
    calls: list[tuple] = []

    def fake_run(self) -> None:
        assert app.state.uvicorn_server is self
        assert self.config.timeout_graceful_shutdown == 5
        app.state.restart_requested = True

    monkeypatch.setattr(daemon.DaemonServer, "run", fake_run)
    monkeypatch.setattr(daemon, "clear_server_state", lambda pid: None)
    monkeypatch.setattr(daemon.os, "execv", lambda exe, argv: calls.append((exe, argv)))

    daemon.run_server(app, host="127.0.0.1", port=0)

    assert calls == [(sys.executable, list(sys.orig_argv))]


def test_run_server_no_reexec_on_normal_shutdown(monkeypatch) -> None:
    app = FastAPI()
    calls: list[tuple] = []
    monkeypatch.setattr(daemon.DaemonServer, "run", lambda self: None)
    monkeypatch.setattr(daemon, "clear_server_state", lambda pid: None)
    monkeypatch.setattr(daemon.os, "execv", lambda exe, argv: calls.append((exe, argv)))

    daemon.run_server(app, host="127.0.0.1", port=0)

    assert calls == []


def test_reconnect_when_engine_in_use_but_now_down_reports_unreachable() -> None:
    # Ollama was wired in at startup but has since quit: not "connected".
    app = _app(reachable=False, active_keys=["ollama"])
    resp = TestClient(app).post("/v1/engine/reconnect")
    assert resp.json() == {"status": "unreachable"}
    assert app.state.uvicorn_server.should_exit is False

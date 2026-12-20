"""Startup wait for the configured local engine (e.g. Ollama booting late)."""

from __future__ import annotations

import pytest

from openjarvis.core.config import JarvisConfig
from openjarvis.engine import _discovery
from openjarvis.engine._discovery import engine_wait_seconds, wait_for_default_engine


class _FakeClock:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class _Engine:
    is_cloud = False

    def __init__(self, results: list[bool]) -> None:
        self._results = results
        self.calls = 0

    def health(self) -> bool:
        self.calls += 1
        idx = min(self.calls - 1, len(self._results) - 1)
        return self._results[idx]


class _CloudEngine(_Engine):
    is_cloud = True


@pytest.fixture
def cfg() -> JarvisConfig:
    c = JarvisConfig()
    c.engine.default = "ollama"
    return c


def _patch(monkeypatch, engine: _Engine, *, registered: bool = True) -> None:
    monkeypatch.setattr(
        _discovery.EngineRegistry, "contains", staticmethod(lambda key: registered)
    )
    monkeypatch.setattr(
        _discovery.EngineRegistry, "get", staticmethod(lambda key: type(engine))
    )
    monkeypatch.setattr(_discovery, "_make_engine", lambda key, config: engine)


def test_returns_true_once_engine_becomes_healthy(monkeypatch, cfg) -> None:
    engine = _Engine([False, False, True])
    _patch(monkeypatch, engine)
    fc = _FakeClock()

    assert wait_for_default_engine(
        cfg, timeout=60, interval=2.0, sleep=fc.sleep, clock=fc.clock
    )
    assert engine.calls == 3
    assert fc.sleeps == [2.0, 2.0]


def test_gives_up_after_timeout(monkeypatch, cfg) -> None:
    engine = _Engine([False])
    _patch(monkeypatch, engine)
    fc = _FakeClock()

    assert not wait_for_default_engine(
        cfg, timeout=5, interval=2.0, sleep=fc.sleep, clock=fc.clock
    )
    assert fc.now <= 6.0


def test_cloud_default_does_not_wait(monkeypatch, cfg) -> None:
    engine = _CloudEngine([False])
    _patch(monkeypatch, engine)
    fc = _FakeClock()

    assert not wait_for_default_engine(
        cfg, timeout=60, sleep=fc.sleep, clock=fc.clock
    )
    assert engine.calls == 0
    assert fc.sleeps == []


def test_unregistered_default_does_not_wait(monkeypatch, cfg) -> None:
    engine = _Engine([False])
    _patch(monkeypatch, engine, registered=False)
    fc = _FakeClock()

    assert not wait_for_default_engine(
        cfg, timeout=60, sleep=fc.sleep, clock=fc.clock
    )
    assert engine.calls == 0


def test_health_exception_counts_as_unhealthy(monkeypatch, cfg) -> None:
    class _Boom(_Engine):
        def health(self) -> bool:
            self.calls += 1
            raise RuntimeError("connection refused")

    engine = _Boom([False])
    _patch(monkeypatch, engine)
    fc = _FakeClock()

    assert not wait_for_default_engine(
        cfg, timeout=4, interval=2.0, sleep=fc.sleep, clock=fc.clock
    )
    assert engine.calls >= 2


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(None, 60.0), ("0", 0.0), ("15", 15.0), ("abc", 60.0), ("-3", 60.0)],
)
def test_engine_wait_seconds_env(monkeypatch, raw, expected) -> None:
    if raw is None:
        monkeypatch.delenv("OPENJARVIS_ENGINE_WAIT_SECONDS", raising=False)
    else:
        monkeypatch.setenv("OPENJARVIS_ENGINE_WAIT_SECONDS", raw)
    assert engine_wait_seconds() == expected


def test_on_wait_called_once_only_when_actually_waiting(monkeypatch, cfg) -> None:
    engine = _Engine([False, False, True])
    _patch(monkeypatch, engine)
    fc = _FakeClock()
    notices: list[int] = []

    wait_for_default_engine(
        cfg, timeout=60, sleep=fc.sleep, clock=fc.clock,
        on_wait=lambda: notices.append(1),
    )
    assert notices == [1]

    healthy = _Engine([True])
    _patch(monkeypatch, healthy)
    notices.clear()
    wait_for_default_engine(
        cfg, timeout=60, sleep=fc.sleep, clock=fc.clock,
        on_wait=lambda: notices.append(1),
    )
    assert notices == []

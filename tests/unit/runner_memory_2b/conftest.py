"""Shared fixtures for the Wave 2B tests."""

from __future__ import annotations

import contextlib

import pytest

from dopemux.mcp import launcher


@pytest.fixture(autouse=True)
def _bridge_backend_is_not_started(monkeypatch):
    """The bridge prepares its sidecar before it serves (W13); tests that run
    ``http_stdio_bridge.main`` use this inert stand-in so no test starts a service
    or reads the project's catalog. ``test_w13_review_fixes`` exercises the real
    ``launcher.bridge_backend`` with fakes of its own."""

    @contextlib.contextmanager
    def inert(service, *, cwd, env=None):
        yield None

    monkeypatch.setattr(launcher, "bridge_backend", inert)

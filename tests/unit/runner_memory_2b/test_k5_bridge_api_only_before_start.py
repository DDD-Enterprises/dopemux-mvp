"""K-5 (#1546): the bridge's API-only policy reaches the sidecar start, not only the session.

`launcher.bridge_backend` runs before `bridge_runtime.runtime_session`, and its
`ensure_backend` can start a stopped dope-memory sidecar. With
DOPEMUX_MCP_BRIDGE_REQUIRE_API_ONLY=true the start must not happen with ingestion
on: a later refusal would leave that container running.
"""

from __future__ import annotations

import os
from types import SimpleNamespace
from typing import Any, Dict, List

import pytest

from dopemux.mcp import bridge_runtime, launcher

from .test_w13_review_fixes import REAL_BRIDGE_BACKEND

POLICY = "DOPEMUX_MCP_BRIDGE_REQUIRE_API_ONLY"


@pytest.fixture
def prep(tmp_path, monkeypatch):
    """The real `bridge_backend` with its collaborators faked; `calls` holds ensure kwargs."""
    runtime_dir = tmp_path / "runtime"
    runtime_dir.mkdir()
    calls: List[Dict[str, Any]] = []
    target = SimpleNamespace(runtime_dir=runtime_dir, identity=SimpleNamespace())

    def ensure(tgt, **kw):
        calls.append(kw)
        return "backend"

    monkeypatch.setattr(launcher, "_git_toplevel", lambda base: tmp_path)
    monkeypatch.setattr(
        launcher, "build_target", lambda root, service, *, catalog, registry_path=None: target
    )
    monkeypatch.setattr(launcher, "_load_catalog", lambda root=None: {})
    monkeypatch.setattr(launcher, "_write_instance_marker", lambda tgt: None)
    monkeypatch.setattr(launcher, "ensure_backend", ensure)
    monkeypatch.setattr(launcher, "bridge_backend", REAL_BRIDGE_BACKEND)
    return SimpleNamespace(calls=calls, cwd=tmp_path, record=runtime_dir / "attached" / str(os.getpid()))


def test_the_policy_name_is_the_bridge_runtimes():
    assert launcher.BRIDGE_API_ONLY_POLICY == bridge_runtime.API_ONLY_POLICY == POLICY


def test_bridge_backend_asks_dope_memory_for_an_api_only_start_under_the_policy(prep):
    with launcher.bridge_backend("dope-memory", cwd=prep.cwd, env={POLICY: "true"}):
        pass
    assert prep.calls[0]["api_only"] is True


@pytest.mark.parametrize(
    "service, env",
    [
        ("dope-memory", {}),
        ("dope-memory", {POLICY: "false"}),
        ("conport", {POLICY: "true"}),  # the policy governs dope-memory ingestion only
    ],
)
def test_bridge_backend_does_not_ask_for_api_only_otherwise(prep, service, env):
    with launcher.bridge_backend(service, cwd=prep.cwd, env=env):
        pass
    assert prep.calls[0]["api_only"] is False


@pytest.mark.parametrize("raw", ["TRUE", "yes", "1", ""])
def test_bridge_backend_refuses_a_malformed_policy_before_any_start(prep, raw):
    with pytest.raises(launcher.LaunchError) as exc:
        with launcher.bridge_backend("dope-memory", cwd=prep.cwd, env={POLICY: raw}):
            pass
    assert exc.value.code == "BRIDGE_POLICY_INVALID"
    assert prep.calls == []
    assert not prep.record.exists()

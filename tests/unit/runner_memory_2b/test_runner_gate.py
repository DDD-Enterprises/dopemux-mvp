"""W03: the per-runner memory gate and the Codex wrapper over it.

Same seams as 2A's gate tests (`mcp_commands._fetch_health`, `mcp_commands.get_token`),
both monkeypatched; every file lives under pytest's tmp_path. No test reads the
keychain, starts a server or opens a socket.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import pytest

from dopemux.auth import TokenNotFoundError
from dopemux.auth.runners import RUNNERS, RunnerSpec
from dopemux.commands import mcp_commands

FAKE_TOKEN = "PLANTED-SECRET-VALUE-w03-gate-tests-only"  # generated for tests; not a real secret
MEMORY_PORT = 43220
CONPORT_PORT = 43204

GOOD_MEMORY: Dict[str, Any] = {
    "auth_mode": "log",
    "identity_required_writes": True,
    "auth_hash_file": "ok",
}
GOOD_CONPORT: Dict[str, Any] = {
    "auth_mode": "log",
    "identity_required_writes": True,
    "auth_principal_column": "ok",
    "auth_hash_file": "ok",
}


@pytest.fixture()
def checkout(tmp_path: Path) -> Path:
    root = tmp_path / "checkout"
    root.mkdir()
    (root / ".git").mkdir()
    (root / ".envrc.dopemux-mcp").write_text(
        f"export DOPE_MEMORY_PORT={MEMORY_PORT}\n"
        f"export CONPORT_HTTP_PORT={CONPORT_PORT}\n"
        "export POSTGRES_PASSWORD=PLANTED-SECRET-VALUE-must-never-be-read\n"
    )
    return root


@pytest.fixture()
def seams(monkeypatch):
    state: Dict[str, Any] = {
        "health": {MEMORY_PORT: dict(GOOD_MEMORY), CONPORT_PORT: dict(GOOD_CONPORT)},
        "token": FAKE_TOKEN,
        "token_principals": [],
    }

    def fake_fetch(port: int) -> Dict[str, Any]:
        return state["health"][port]

    def fake_get_token(principal: str) -> str:
        state["token_principals"].append(principal)
        if isinstance(state["token"], Exception):
            raise state["token"]
        return state["token"]

    monkeypatch.setattr(mcp_commands, "_fetch_health", fake_fetch)
    monkeypatch.setattr(mcp_commands, "get_token", fake_get_token)
    return state


def failed_names(gate) -> set:
    """Check names that failed, without the `:<detail>` suffix."""
    return {check.name.split(":", 1)[0] for check in gate.checks if not check.ok}


@pytest.mark.parametrize("runner", sorted(RUNNERS))
def test_gate_passes_in_log_mode_with_a_token(checkout, seams, runner):
    gate = mcp_commands.evaluate_runner_memory_gate(checkout, runner)

    assert gate.ok is True, gate.failures
    assert gate.failures == ()
    assert seams["token_principals"] == [RUNNERS[runner].principal]
    assert sorted(gate.log_mode_servers) == ["conport", "dope-memory"]


def test_gate_never_carries_the_token_in_the_result(checkout, seams):
    gate = mcp_commands.evaluate_runner_memory_gate(checkout, "grok")

    assert FAKE_TOKEN not in repr(gate)
    assert "PLANTED-SECRET-VALUE-must-never-be-read" not in repr(gate)


def test_gate_names_principal_isolation_for_a_blocked_runner(checkout, seams, monkeypatch):
    monkeypatch.setitem(
        RUNNERS,
        "blocked-fixture",
        RunnerSpec("blocked-fixture", "runner:blocked-fixture", (), "blocked"),
    )

    gate = mcp_commands.evaluate_runner_memory_gate(checkout, "blocked-fixture")

    assert gate.ok is False
    assert "principal-isolation" in failed_names(gate)
    assert any("blocked-fixture" in failure for failure in gate.failures)


@pytest.mark.parametrize("runner", sorted(RUNNERS))
def test_isolation_check_passes_for_every_real_runner(runner):
    check = mcp_commands._check_principal_isolation(RUNNERS[runner])

    assert check.ok is True
    assert check.name == f"principal-isolation:{runner}"


def test_isolation_check_fails_closed_for_blocked():
    spec = RunnerSpec("fixture", "runner:fixture", (), "blocked")

    check = mcp_commands._check_principal_isolation(spec)

    assert check.ok is False
    assert "fixture" in check.detail


def test_gate_fails_closed_for_a_runner_with_no_spec(checkout, seams):
    gate = mcp_commands.evaluate_runner_memory_gate(checkout, "agy")

    assert gate.ok is False
    assert "principal-isolation" in failed_names(gate)
    assert seams["token_principals"] == []


def test_gate_names_the_missing_token_of_that_runner_only(checkout, seams):
    seams["token"] = TokenNotFoundError("none")

    gate = mcp_commands.evaluate_runner_memory_gate(checkout, "commandcode")

    assert failed_names(gate) == {"runner-token"}
    assert len(gate.failures) == 1
    assert "runner:commandcode" in gate.failures[0]
    assert "dopemux auth issue runner:commandcode --apply" in gate.failures[0]


def test_gate_fails_when_a_server_is_off(checkout, seams):
    seams["health"][MEMORY_PORT]["auth_mode"] = "off"

    gate = mcp_commands.evaluate_runner_memory_gate(checkout, "copilot")

    assert gate.ok is False
    assert failed_names(gate) == {"memory-health"}


def test_codex_wrapper_equals_the_generic_gate(checkout, seams):
    wrapped = mcp_commands.evaluate_codex_memory_gate(checkout)
    generic = mcp_commands.evaluate_runner_memory_gate(checkout, "codex")

    assert wrapped == generic
    assert wrapped.ok is True
    assert seams["token_principals"] == ["runner:codex", "runner:codex"]


def test_codex_gate_class_name_is_still_an_alias():
    assert mcp_commands.CodexMemoryGate is mcp_commands.RunnerMemoryGate
    assert RUNNERS["codex"].principal == mcp_commands.CODEX_MEMORY_PRINCIPAL

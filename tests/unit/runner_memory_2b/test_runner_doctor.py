"""W08: the installed-config doctor (`dopemux mcp doctor --runners`).

Every repo and home is a pytest tmp_path. The /health fetch inside
`_check_memory_server_health` (`mcp_commands._fetch_health` / `_health_port`) is
stubbed; no test opens a socket, reads the keychain, starts a server or runs a
runner. Planted values are fake.
"""

from __future__ import annotations

import io
import json
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest
from click.testing import CliRunner

from dopemux.auth.runners import RUNNERS
from dopemux.commands import mcp_commands
from dopemux.mcp import bridge_runtime, runner_doctor, runner_configs

PLANTED = "PLANTED-SECRET-VALUE"
FIXTURES = Path(__file__).parent / "doctor_fixtures"

GOOD_MEMORY: Dict[str, Any] = {
    "auth_mode": "log",
    "identity_required_writes": True,
    "auth_hash_file": "ok",
}
GOOD_CONPORT: Dict[str, Any] = {**GOOD_MEMORY, "auth_principal_column": "ok"}


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "checkout"
    root.mkdir()
    (root / ".git").mkdir()
    return root


@pytest.fixture()
def home(tmp_path: Path) -> Path:
    path = tmp_path / "fakehome"
    path.mkdir()
    return path


@pytest.fixture()
def healthy(monkeypatch):
    """Both servers answer /health with a body the bridge accepts."""
    bodies = {"dope-memory": dict(GOOD_MEMORY), "conport": dict(GOOD_CONPORT)}
    _stub_health(monkeypatch, bodies)
    return bodies


def _stub_health(monkeypatch, bodies: Dict[str, Optional[Dict[str, Any]]]) -> None:
    ports = {"DOPE_MEMORY_PORT": 43220, "CONPORT_HTTP_PORT": 43204}
    by_port = {43220: "dope-memory", 43204: "conport"}
    monkeypatch.setattr(mcp_commands, "_health_port", lambda repo_path, key: ports[key])

    def fetch(port: int) -> Dict[str, Any]:
        body = bodies.get(by_port[port])
        if body is None:
            raise mcp_commands._HealthProbeError("unreachable")
        return body

    monkeypatch.setattr(mcp_commands, "_fetch_health", fetch)


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _bridge_json(runner: str, shared: bool) -> Dict[str, Any]:
    entries = runner_configs.memory_bridge_entries(runner, shared_file=shared)
    return {
        "mcpServers": {
            name: {"command": command, "args": list(args)} for name, (command, args) in entries.items()
        }
    }


def _write_bridge_json(path: Path, runner: str, shared: bool) -> None:
    _write(path, json.dumps(_bridge_json(runner, shared)))


def _codes(report: runner_doctor.RunnerReport) -> List[str]:
    return [finding.code for finding in report.findings]


def _inspect(name: str, repo: Path, home: Path) -> runner_doctor.RunnerReport:
    return runner_doctor.inspect_runner(RUNNERS[name], repo, home)


def _run_cli(repo: Path, home: Path, *flags: str):
    return CliRunner().invoke(
        mcp_commands.mcp,
        ["doctor", "--repo", str(repo), "--runners", *flags],
        env={"HOME": str(home)},
    )


# ---- plan Task 8 tests ---------------------------------------------------------------


@pytest.mark.parametrize(
    "fixture,dest",
    [
        ("header.mcp.json", ".mcp.json"),
        ("env.mcp.json", ".mcp.json"),
        ("url_userinfo.mcp.json", ".mcp.json"),
        ("nested_toml.config.toml", ".codex/config.toml"),
        ("jsonc.mcp.json", ".mcp.json"),
    ],
)
@pytest.mark.parametrize("as_json", [False, True])
def test_no_config_value_reaches_output(fixture, dest, as_json, repo, home, healthy):
    shutil.copy(FIXTURES / fixture, _write(repo / dest, "").parent / Path(dest).name)
    result = _run_cli(repo, home, *(["--json"] if as_json else []))
    assert result.exit_code == 0, result.output
    assert PLANTED not in result.output
    if as_json:
        json.loads(result.output)
    # The planted file was read and its key name reported, not skipped.
    assert "LITERAL_SECRET" in result.output


def test_unparseable_config_is_reported_by_path_only(repo, home, healthy):
    shutil.copy(FIXTURES / "unparseable.config.toml", _write(repo / ".codex" / "config.toml", "").parent / "config.toml")
    report = _inspect("codex", repo, home)
    assert _codes(report) == ["UNPARSEABLE"]
    finding = report.findings[0]
    assert finding.path == ".codex/config.toml"
    assert PLANTED not in repr(report)
    assert PLANTED not in _run_cli(repo, home).output


def test_direct_http_entry_is_reported(repo, home):
    _write(
        repo / ".mcp.json",
        json.dumps({"mcpServers": {"conport": {"type": "sse", "url": "http://localhost:3005/sse"}}}),
    )
    report = _inspect("claude", repo, home)
    assert _codes(report) == ["DIRECT_HTTP"]
    assert report.findings[0].entry == "conport"


@pytest.mark.parametrize("shared_file", [".mcp.json", "~/.claude.json"])
def test_principal_in_a_shared_file_is_reported(shared_file, repo, home):
    target = home / ".claude.json" if shared_file.startswith("~") else repo / shared_file
    _write_bridge_json(target, "claude", shared=False)  # carries --principal
    report = _inspect("claude", repo, home)
    assert _codes(report) == ["SHARED_PRINCIPAL", "SHARED_PRINCIPAL"]
    assert {f.entry for f in report.findings} == {"conport", "dope-memory"}


def test_shared_file_without_principal_is_bridge_ok(repo, home):
    _write_bridge_json(repo / ".mcp.json", "claude", shared=True)
    assert _codes(_inspect("claude", repo, home)) == ["BRIDGE_OK", "BRIDGE_OK"]


def test_drift_is_reported(repo, home):
    payload = _bridge_json("claude", shared=True)
    payload["mcpServers"]["conport"]["args"] = payload["mcpServers"]["conport"]["args"] + ["--extra"]
    _write(repo / ".mcp.json", json.dumps(payload))
    assert sorted(_codes(_inspect("claude", repo, home))) == ["BRIDGE_OK", "DRIFT"]


def test_stale_7890_is_reported(repo, home):
    _write(
        repo / ".mcp.json",
        json.dumps({"mcpServers": {"task-orchestrator": {"type": "http", "url": "http://localhost:7890/mcp"}}}),
    )
    codes = _codes(_inspect("claude", repo, home))
    assert "STALE_7890" in codes


def test_log_mode_and_unverified_calls_are_reported(repo, monkeypatch):
    _stub_health(
        monkeypatch,
        {
            "dope-memory": {**GOOD_MEMORY, "auth_unverified_calls": {"runner:claude": 7}},
            "conport": {**GOOD_CONPORT, "auth_mode": "enforce", "auth_unverified_calls": {"runner:codex": 0}},
        },
    )
    state = runner_doctor.read_server_auth_state(repo)
    assert state["dope-memory"].status == "OK"
    assert "SERVER_LOG_MODE" in state["dope-memory"].codes
    assert "UNVERIFIED_CALLS" in state["dope-memory"].codes
    assert state["dope-memory"].unverified_calls == 7
    assert state["conport"].codes == ()


def test_unreachable_health_is_unknown_not_ok(repo, monkeypatch):
    _stub_health(monkeypatch, {"dope-memory": None, "conport": dict(GOOD_CONPORT)})
    state = runner_doctor.read_server_auth_state(repo)
    assert state["dope-memory"].status == "UNKNOWN"
    assert state["dope-memory"].codes == ()
    assert state["conport"].status == "OK"


def test_missing_interpreter_is_reported(repo, home):
    _write(
        repo / ".mcp.json",
        json.dumps({"mcpServers": {"conport": {"command": str(repo / "no-such-python"), "args": ["x"]}}}),
    )
    codes = _codes(_inspect("claude", repo, home))
    assert "MISSING_INTERPRETER" in codes


def test_own_file_entry_without_a_principal_is_reported(repo, home):
    _write_bridge_json(home / ".copilot" / "mcp-config.json", "copilot", shared=True)
    report = _inspect("copilot", repo, home)
    assert _codes(report) == ["OWN_FILE_NO_PRINCIPAL", "OWN_FILE_NO_PRINCIPAL"]


def test_own_file_with_principal_is_bridge_ok(repo, home):
    _write_bridge_json(home / ".copilot" / "mcp-config.json", "copilot", shared=False)
    assert _codes(_inspect("copilot", repo, home)) == ["BRIDGE_OK", "BRIDGE_OK"]


def test_grok_without_its_own_entry_is_reported_as_shadowed(repo, home):
    _write_bridge_json(repo / ".mcp.json", "claude", shared=True)
    report = _inspect("grok", repo, home)
    assert _codes(report).count("SHADOWED_BY_SHARED") == 2
    # With its own entries present, the shared ones are outranked.
    own = runner_configs.merge_grok_config_toml("", {"servers": {"conport": {}, "dope-memory": {}}})
    _write(repo / ".grok" / "config.toml", own)
    assert "SHADOWED_BY_SHARED" not in _codes(_inspect("grok", repo, home))
    own_ok = [f for f in _inspect("grok", repo, home).findings if f.path == ".grok/config.toml"]
    assert [f.code for f in own_ok] == ["BRIDGE_OK", "BRIDGE_OK"]


def test_out_of_scope_runners_are_named_and_not_read(repo, home, healthy, monkeypatch):
    for rel in ("opencode.jsonc", ".opencode/opencode.jsonc", ".agents/mcp_config.json"):
        _write(repo / rel, f'{{"token": "{PLANTED}"}}')
    _write(home / ".config" / "opencode" / "opencode.json", f'{{"token": "{PLANTED}"}}')
    reads: List[str] = []
    real = runner_doctor._read_text

    def spy(path: Path) -> str:
        reads.append(str(path))
        return real(path)

    monkeypatch.setattr(runner_doctor, "_read_text", spy)
    result = _run_cli(repo, home, "--json")
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    out = {r["runner"]: r for r in payload["runners"] if r["findings"] and r["findings"][0]["code"] == "OUT_OF_SCOPE"}
    assert set(out) == {"opencode", "agy"}
    assert not [p for p in reads if "opencode" in p or ".agents" in p]
    assert PLANTED not in result.output


# ---- T08 tests -----------------------------------------------------------------------


@pytest.mark.parametrize("value", ["missing", "invalid", "unconfigured"])
def test_hash_file_not_ok_is_reported_as_unqualified(value, repo, monkeypatch):
    _stub_health(
        monkeypatch,
        {"dope-memory": {**GOOD_MEMORY, "auth_hash_file": value}, "conport": dict(GOOD_CONPORT)},
    )
    state = runner_doctor.read_server_auth_state(repo)["dope-memory"]
    assert state.status == "SERVER_UNQUALIFIED"
    assert "SERVER_UNQUALIFIED" in state.codes
    assert ("auth_hash_file", value) in state.failing


def test_auth_mode_off_is_reported_as_unqualified(repo, monkeypatch):
    _stub_health(
        monkeypatch,
        {"dope-memory": {**GOOD_MEMORY, "auth_mode": "off"}, "conport": dict(GOOD_CONPORT)},
    )
    state = runner_doctor.read_server_auth_state(repo)["dope-memory"]
    assert state.status == "SERVER_UNQUALIFIED"
    assert ("auth_mode", "off") in state.failing


def test_unexpected_health_value_is_not_printed(repo, home, monkeypatch):
    _stub_health(
        monkeypatch,
        {
            "dope-memory": {**GOOD_MEMORY, "auth_hash_file": PLANTED, "auth_mode": PLANTED},
            "conport": dict(GOOD_CONPORT),
        },
    )
    for flags in ((), ("--json",)):
        result = _run_cli(repo, home, *flags)
        assert result.exit_code == 0, result.output
        assert PLANTED not in result.output
        assert "unexpected" in result.output


@pytest.mark.parametrize("as_json", [False, True])
def test_doctor_says_bridge_startup_is_not_checked(as_json, repo, home, healthy):
    result = _run_cli(repo, home, *(["--json"] if as_json else []))
    assert result.exit_code == 0, result.output
    if as_json:
        assert json.loads(result.output)["bridge_startup"] == "NOT_CHECKED"
    else:
        last = result.output.rstrip().splitlines()[-1]
        assert last == runner_doctor.NOT_CHECKED_LINE
        assert "DOPEMUX_MCP_BRIDGE_REQUIRE_API_ONLY" in last


def test_runner_is_not_summarised_ok_while_a_server_is_unqualified_or_unknown(repo, home, monkeypatch):
    _write_bridge_json(repo / ".mcp.json", "claude", shared=True)
    _stub_health(monkeypatch, dict(bodies_ok := {"dope-memory": dict(GOOD_MEMORY), "conport": dict(GOOD_CONPORT)}))
    report = runner_doctor.run_runner_doctor(repo, home)
    assert report.status_of("claude") == "OK"
    _stub_health(monkeypatch, {**bodies_ok, "dope-memory": {**GOOD_MEMORY, "auth_mode": "off"}})
    assert runner_doctor.run_runner_doctor(repo, home).status_of("claude") == "SERVER_UNQUALIFIED"
    _stub_health(monkeypatch, {**bodies_ok, "dope-memory": None})
    assert runner_doctor.run_runner_doctor(repo, home).status_of("claude") == "UNKNOWN"


class _Response(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Opener:
    def __init__(self, body: Dict[str, Any]):
        self._raw = json.dumps(body).encode()

    def open(self, request, timeout=None):
        return _Response(self._raw)


HEALTH_BODIES = {
    "all_good": GOOD_CONPORT,
    "hash_ok_alt_mode": {**GOOD_CONPORT, "auth_mode": "enforce"},
    "hash_missing": {**GOOD_CONPORT, "auth_hash_file": "missing"},
    "hash_invalid": {**GOOD_CONPORT, "auth_hash_file": "invalid"},
    "hash_unconfigured": {**GOOD_CONPORT, "auth_hash_file": "unconfigured"},
    "hash_absent": {k: v for k, v in GOOD_CONPORT.items() if k != "auth_hash_file"},
    "mode_off": {**GOOD_CONPORT, "auth_mode": "off"},
    "identity_false": {**GOOD_CONPORT, "identity_required_writes": False},
    "column_partial": {**GOOD_CONPORT, "auth_principal_column": "partial"},
}


@pytest.mark.parametrize("server", ["conport", "dope-memory"])
@pytest.mark.parametrize("name", sorted(HEALTH_BODIES))
def test_doctor_and_bridge_agree_on_health_bodies(name, server, repo, monkeypatch):
    body = HEALTH_BODIES[name]
    opener = _Opener(body)
    monkeypatch.setattr(bridge_runtime, "_HEALTH_OPENER", opener)
    monkeypatch.setattr(mcp_commands, "_HEALTH_OPENER", opener)
    ports = {"DOPE_MEMORY_PORT": 43220, "CONPORT_HTTP_PORT": 43204}
    monkeypatch.setattr(mcp_commands, "_health_port", lambda repo_path, key: ports[key])
    try:
        bridge_runtime._health(ports["CONPORT_HTTP_PORT" if server == "conport" else "DOPE_MEMORY_PORT"], server)
        bridge_accepts = True
    except bridge_runtime.BridgeRuntimeError:
        bridge_accepts = False
    state = runner_doctor.read_server_auth_state(repo)[server]
    assert (state.status != "SERVER_UNQUALIFIED") is bridge_accepts
    assert (state.status == "OK") is bridge_accepts
    # Sanity: the set holds both outcomes for ConPort.
    if server == "conport" and name == "all_good":
        assert bridge_accepts
    if server == "conport" and name == "column_partial":
        assert not bridge_accepts

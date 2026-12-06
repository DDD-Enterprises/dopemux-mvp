"""W04: the bridge resolves the principal from runner markers (plan Task 4, truth table).

Every doubtful row refuses: a refusal answers the first JSON-RPC request with an
error, exits 2 and never sends a request (no discovery, no token, no network).
"""

from __future__ import annotations

import io
import json
import stat
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Dict, Optional

import pytest

from dopemux.auth import keychain
from dopemux.mcp import http_stdio_bridge as bridge
from dopemux.mcp.http_stdio_bridge import BridgeStartupError, resolve_principal

MARKER_VARS = (
    "CLAUDECODE",
    "GROK_SESSION_ID",
    "COMMANDCODE_SCRATCHPAD",
    "COPILOT_AGENT_SESSION_ID",
)
CLAUDE = {"CLAUDECODE": "1"}
GROK = {"GROK_SESSION_ID": "x"}
CLAUDE_AND_GROK = {"CLAUDECODE": "1", "GROK_SESSION_ID": "x"}

# (markers in the environment, --principal, expected principal or None for a refusal)
TRUTH_TABLE = [
    pytest.param({}, "runner:codex", "runner:codex", id="none-given"),
    pytest.param({}, None, None, id="none-absent-refuses"),
    pytest.param(CLAUDE, None, "runner:claude", id="one-absent-takes-the-marker"),
    pytest.param(GROK, None, "runner:grok", id="one-absent-takes-the-marker-grok"),
    pytest.param(CLAUDE, "runner:claude", "runner:claude", id="one-same"),
    pytest.param(CLAUDE, "runner:grok", None, id="one-different-refuses"),
    pytest.param(CLAUDE, "runner:codex", None, id="one-different-codex-refuses"),
    pytest.param(CLAUDE_AND_GROK, "runner:grok", "runner:grok", id="two-one-of-them"),
    pytest.param(CLAUDE_AND_GROK, "runner:claude", "runner:claude", id="two-the-other-of-them"),
    pytest.param(CLAUDE_AND_GROK, "runner:codex", None, id="two-not-one-of-them-refuses"),
    pytest.param(CLAUDE_AND_GROK, None, None, id="two-absent-refuses"),
]


@pytest.mark.parametrize("markers,cli,expected", TRUTH_TABLE)
def test_resolve_principal(markers: Dict[str, str], cli: Optional[str], expected: Optional[str]):
    if expected is None:
        with pytest.raises(BridgeStartupError):
            resolve_principal(cli, markers)
    else:
        assert resolve_principal(cli, markers) == expected


def test_a_refusal_message_names_the_markers_found_and_the_fix():
    with pytest.raises(BridgeStartupError) as excinfo:
        resolve_principal(None, CLAUDE_AND_GROK)

    message = str(excinfo.value)
    assert "runner:claude" in message and "runner:grok" in message
    assert "--principal" in message


def test_grok_started_from_claude_resolves_to_grok_from_its_own_file():
    env = {"CLAUDECODE": "1", "GROK_SESSION_ID": "x"}

    assert resolve_principal("runner:grok", env) == "runner:grok"


def test_shared_file_entry_with_two_markers_refuses():
    with pytest.raises(BridgeStartupError):
        resolve_principal(None, {"CLAUDECODE": "1", "GROK_SESSION_ID": "x"})


def test_child_with_inherited_parent_marker_cannot_write_as_parent():
    # Grok started from Claude: it must never come out as runner:claude.
    assert resolve_principal("runner:grok", CLAUDE_AND_GROK) != "runner:claude"
    # An entry that names no principal cannot choose between the two.
    with pytest.raises(BridgeStartupError):
        resolve_principal(None, CLAUDE_AND_GROK)
    # Only the parent's marker is present but the file names the child: refuse.
    with pytest.raises(BridgeStartupError):
        resolve_principal("runner:grok", CLAUDE)


def test_codex_env_with_no_marker_needs_its_principal():
    assert resolve_principal("runner:codex", {"PATH": "/usr/bin"}) == "runner:codex"
    with pytest.raises(BridgeStartupError):
        resolve_principal(None, {"PATH": "/usr/bin"})


def test_a_prefix_or_look_alike_name_is_not_a_marker():
    env = {"CLAUDE_CMD": "x", "CLAUDE_CODE_OAUTH_TOKEN": "x", "GROK": "x", "CLAUDECODE_X": "x"}

    assert resolve_principal("runner:codex", env) == "runner:codex"
    with pytest.raises(BridgeStartupError):
        resolve_principal(None, env)


# --------------------------------------------------------------------------
# through main()
# --------------------------------------------------------------------------

INIT = {
    "jsonrpc": "2.0",
    "id": 7,
    "method": "initialize",
    "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}},
}


@pytest.fixture
def clean_env(monkeypatch):
    for name in MARKER_VARS:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def _run_main(monkeypatch, capsys, argv, messages=(INIT,)):
    monkeypatch.setattr("sys.stdin", io.StringIO("".join(json.dumps(m) + "\n" for m in messages)))
    capsys.readouterr()
    code = bridge.main(argv)
    out = capsys.readouterr()
    lines = [json.loads(line) for line in out.out.splitlines() if line.strip()]
    return code, lines, out.err


@pytest.mark.parametrize(
    "markers,argv",
    [
        ({}, ["--server", "dope-memory"]),
        (CLAUDE_AND_GROK, ["--server", "conport"]),
        (CLAUDE, ["--server", "dope-memory", "--principal", "runner:grok"]),
    ],
    ids=["no-marker-no-principal", "two-markers-no-principal", "one-marker-other-principal"],
)
def test_a_refusal_answers_the_first_request_and_exits_2(clean_env, capsys, markers, argv):
    for name, value in markers.items():
        clean_env.setenv(name, value)

    def _must_not_run(*_args, **_kwargs):
        raise AssertionError("a refused start must not look up a port, a token or the network")

    clean_env.setattr(bridge, "discover_profile", _must_not_run)
    clean_env.setattr(bridge, "get_token", _must_not_run)
    clean_env.setattr("urllib.request.urlopen", _must_not_run)
    clean_env.setattr("urllib.request.build_opener", _must_not_run)

    code, lines, err = _run_main(clean_env, capsys, argv)

    assert code == 2
    assert len(lines) == 1
    assert lines[0]["id"] == 7
    assert lines[0]["error"]["code"] == bridge.SERVER_ERROR_CODE  # -32000
    assert "result" not in lines[0]
    assert "--principal" in lines[0]["error"]["message"] or "marker" in lines[0]["error"]["message"]
    assert err.strip()


def test_main_without_server_and_without_principal_is_the_unchanged_base_url_parse_path(clean_env):
    # --principal without --server stays a parser error.
    with pytest.raises(SystemExit) as excinfo:
        bridge.main(["--base-url", "http://localhost:1", "--principal", "runner:codex"])
    assert excinfo.value.code == 2


def test_a_single_marker_passes_resolution_and_reaches_discovery(clean_env, capsys, tmp_path):
    clean_env.setenv("GROK_SESSION_ID", "x")
    (tmp_path / ".git").mkdir()  # a checkout root with no envrc: discovery is what fails
    clean_env.chdir(tmp_path)

    code, lines, _err = _run_main(clean_env, capsys, ["--server", "dope-memory"])

    assert code == 2
    assert "dopemux mcp init" in lines[0]["error"]["message"]  # not a marker refusal


def test_no_envrc_error_names_dopemux_mcp_init(clean_env, capsys, tmp_path):
    (tmp_path / ".git").mkdir()
    clean_env.chdir(tmp_path)

    code, lines, err = _run_main(clean_env, capsys, ["--server", "dope-memory", "--principal", "runner:codex"])

    assert code == 2
    assert lines[0]["id"] == 7
    assert "dopemux mcp init" in lines[0]["error"]["message"]
    assert "dopemux mcp init" in err


# --------------------------------------------------------------------------
# a keychain the MCP child cannot read (stubbed SECURITY_BIN)
# --------------------------------------------------------------------------


def _checkout_with_envrc(root: Path) -> None:
    (root / ".git").mkdir()
    (root / ".envrc.dopemux-mcp").write_text("DOPE_MEMORY_PORT=1\n")


def _stub_security(path: Path, body: str) -> Path:
    path.write_text("#!/bin/sh\n" + body + "\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def test_security_failure_or_timeout_fails_startup_without_hanging(clean_env, capsys, tmp_path):
    _checkout_with_envrc(tmp_path)
    clean_env.chdir(tmp_path)

    # The fake checkout has no provable Git identity, so the runtime custody step that main
    # added ahead of the token read would stop first. This test is about the keychain read,
    # so it uses the same explicit synthetic custody as the 2A protocol tests (no production bypass).
    @contextmanager
    def fake_runtime(discovery):
        yield lambda: None

    clean_env.setattr(bridge, "runtime_session", fake_runtime)
    argv = ["--server", "dope-memory", "--principal", "runner:codex"]

    # (a) the keychain read fails (locked, no login session): exit 1 from security
    clean_env.setattr(keychain, "SECURITY_BIN", str(_stub_security(tmp_path / "sec-fail", "exit 1")))
    started = time.monotonic()
    code, lines, err = _run_main(clean_env, capsys, argv)
    assert code == 2 and time.monotonic() - started < 5
    assert lines[0]["id"] == 7 and lines[0]["error"]["code"] == bridge.SERVER_ERROR_CODE
    assert "runner:codex" in lines[0]["error"]["message"]

    # (b) the keychain read never answers: the helper's own timeout ends it
    clean_env.setattr(keychain, "SECURITY_BIN", str(_stub_security(tmp_path / "sec-hang", "exec sleep 30")))
    clean_env.setattr(keychain, "TIMEOUT_SECONDS", 0.3)
    started = time.monotonic()
    code, lines, err = _run_main(clean_env, capsys, argv)
    assert code == 2 and time.monotonic() - started < 5
    assert lines[0]["id"] == 7 and "timed out" in lines[0]["error"]["message"]
    assert "PLANTED" not in err

"""Tests for the W0 probe server (MACRO-DMX-RUNNER-MEMORY-2B-001, W0A).

Rules under test: R05 (env filter), R06 (stdio stub + record), R07 (the two
keychain checks), and the W0A-S1 requirement that planted secrets never reach
the record.

No test here can reach the real `security` binary. Every test that starts the
probe (in process or as a subprocess) points DOPEMUX_W0_SECURITY_BIN, or the
explicit `security_bin` argument, at a stub script in tmp_path. The stub logs
its argv, so each test proves the stub and not the real binary ran.
"""

from __future__ import annotations

import importlib.util
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

KIT_DIR = Path(__file__).resolve().parent
PROBE_PATH = KIT_DIR / "probe_mcp_server.py"

STUB_BYTES = "STUB-SECRET-BYTES-0123456789"  # 28 chars; must never reach a record
SECURITY_ENV = "DOPEMUX_W0_SECURITY_BIN"


def _load_probe():
    spec = importlib.util.spec_from_file_location("probe_mcp_server", PROBE_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def probe():
    return _load_probe()


def _write_exec(path: Path, body: str) -> Path:
    path.write_text(body)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


@pytest.fixture
def stub_security(tmp_path: Path):
    """A fake `security`: logs argv; prints STUB_BYTES and exits 0 when -w is
    present, otherwise exits 44 (item not found)."""
    calls = tmp_path / "stub_security_calls.log"
    script = _write_exec(
        tmp_path / "stub_security.sh",
        "#!/bin/sh\n"
        f'echo "$@" >> "{calls}"\n'
        'for a in "$@"; do\n'
        '  if [ "$a" = "-w" ]; then echo "' + STUB_BYTES + '"; exit 0; fi\n'
        "done\n"
        "exit 44\n",
    )
    return script, calls


# ---------------------------------------------------------------- R05 filter


def test_filter_records_marker_value(probe):
    out = probe.filter_env({"CLAUDECODE": "1", "TERM_PROGRAM": "Apple_Terminal"})
    assert out["values"]["CLAUDECODE"] == "1"
    assert out["values"]["TERM_PROGRAM"] == "Apple_Terminal"
    assert out["names"] == ["CLAUDECODE", "TERM_PROGRAM"]


@pytest.mark.parametrize(
    "name",
    [
        "API_KEY",  # no allowed prefix
        "CODEX_API_KEY",  # prefix ok, KEY denied
        "CLAUDE_TOKEN",  # prefix ok, TOKEN denied
        "GROK_SECRET",
        "AGY_PASSWORD",
        "COPILOT_GITHUB_AUTH",
        "OPENCODE_CREDENTIALS",
        "claude_token",  # lowercase: prefix is case sensitive -> name only
        "CLAUDE_Api_Key",  # prefix ok, denied substring compared case-insensitively
        "Codex_Secret_Thing",  # prefix is case sensitive, so name only either way
        "PATH",
        "HOME",
    ],
)
def test_filter_withholds_value_but_keeps_name(probe, name):
    out = probe.filter_env({name: "PLANTED"})
    assert name in out["names"]
    assert name not in out["values"]
    assert "PLANTED" not in json.dumps(out)


@pytest.mark.parametrize(
    "value",
    [
        "x" * 33,  # too long
        "has space",
        "path/with/slash",
        "1\n",  # trailing newline must not slip through `$`
        "a=b",
        "café",
    ],
)
def test_filter_withholds_bad_values(probe, value):
    out = probe.filter_env({"CODEX_HOME": value})
    assert "CODEX_HOME" in out["names"]
    assert "CODEX_HOME" not in out["values"]


def test_filter_value_length_boundary_and_empty(probe):
    out = probe.filter_env({"GROK_A": "x" * 32, "GROK_B": ""})
    assert out["values"]["GROK_A"] == "x" * 32
    assert out["values"]["GROK_B"] == ""


def test_filter_allowed_charset(probe):
    out = probe.filter_env({"AGY_V": "aZ09._-"})
    assert out["values"]["AGY_V"] == "aZ09._-"


def test_planted_secrets_absent_from_filter_output(probe):
    out = probe.filter_env(
        {
            "API_KEY": "PLANTED",
            "CODEX_API_KEY": "PLANTED",
            "CLAUDE_TOKEN": "PLANTED",
            "CLAUDECODE": "1",
        }
    )
    assert "PLANTED" not in json.dumps(out)
    assert out["values"] == {"CLAUDECODE": "1"}


# ------------------------------------------------- R07 checks (in-process stub)


def test_security_default_path_and_override(probe, monkeypatch):
    monkeypatch.delenv(SECURITY_ENV, raising=False)
    assert probe.security_bin() == "/usr/bin/security"
    monkeypatch.setenv(SECURITY_ENV, "/tmp/some-stub")
    assert probe.security_bin() == "/tmp/some-stub"


def test_keychain_checks_use_exact_args_and_drop_bytes(probe, stub_security):
    script, calls = stub_security
    absent = probe.keychain_absent_check(str(script))
    read = probe.keychain_read_check(str(script))
    assert absent == 44
    assert read == {"exit": 0, "bytes": len(STUB_BYTES)}
    assert STUB_BYTES not in json.dumps({"absent": absent, "read": read})
    logged = calls.read_text().splitlines()
    assert logged == [
        "find-generic-password -s dopemux-mcp -a runner:w0-absent",
        "find-generic-password -s dopemux-mcp-probe -a probe -w",
    ]


def test_keychain_timeout_is_a_string_not_an_exit_code(probe, tmp_path):
    hang = _write_exec(tmp_path / "hang.sh", "#!/bin/sh\nexec sleep 30\n")
    assert probe.keychain_absent_check(str(hang), timeout=0.5) == "timeout"
    assert probe.keychain_read_check(str(hang), timeout=0.5) == {
        "exit": "timeout",
        "bytes": None,
    }


def test_keychain_launch_failure_is_error_class_name(probe, tmp_path):
    missing = str(tmp_path / "does-not-exist")
    assert probe.keychain_absent_check(missing) == "error:FileNotFoundError"
    assert probe.keychain_read_check(missing) == {
        "exit": "error:FileNotFoundError",
        "bytes": None,
    }


# ------------------------------------------- R06 stdio probe (subprocess, stub)


def _run_probe(tmp_path: Path, stub_script: Path, extra_env: dict, requests: list, cwd: Path | None = None):
    """Start the probe as a real subprocess with a minimal explicit env.

    DOPEMUX_W0_SECURITY_BIN is always set to the stub: this helper is the only
    way these tests start the probe, so none can reach the real binary.
    """
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    py_stub = bindir / "python"
    if not py_stub.exists():
        _write_exec(py_stub, "#!/bin/sh\nexit 3\n")  # `import dopemux` fails
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = {
        "PATH": f"{bindir}:/usr/bin:/bin",
        "HOME": str(home),
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_SYSTEM": "/dev/null",
        SECURITY_ENV: str(stub_script),
    }
    env.update(extra_env)
    assert env[SECURITY_ENV] == str(stub_script)
    record_path = tmp_path / "records.jsonl"
    stdin_text = "".join(json.dumps(r) + "\n" for r in requests)
    proc = subprocess.run(
        [sys.executable, str(PROBE_PATH), str(record_path)],
        input=stdin_text,
        capture_output=True,
        text=True,
        timeout=90,
        env=env,
        cwd=str(cwd or tmp_path),
    )
    return proc, record_path


def _responses(stdout: str):
    lines = [ln for ln in stdout.splitlines() if ln.strip()]
    return [json.loads(ln) for ln in lines]  # every stdout line must be JSON


def test_probe_over_stdio_and_planted_values_never_recorded(tmp_path, stub_security):
    script, calls = stub_security
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "method": "notifications/something-unknown"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
         "params": {"name": "probe_ping", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 4, "method": "resources/list"},
    ]
    proc, record_path = _run_probe(
        tmp_path,
        script,
        {
            "API_KEY": "PLANTED",
            "CODEX_API_KEY": "PLANTED",
            "CLAUDE_TOKEN": "PLANTED",
            "CLAUDECODE": "1",
        },
        requests,
    )
    assert proc.returncode == 0, proc.stderr

    resp = _responses(proc.stdout)
    # four requests with ids; the two notifications get no response
    assert [r["id"] for r in resp] == [1, 2, 3, 4]
    init, listing, call, unknown = resp
    assert init["result"]["protocolVersion"] == "2025-03-26"  # echoed
    assert init["result"]["capabilities"] == {"tools": {}}
    tools = listing["result"]["tools"]
    assert [t["name"] for t in tools] == ["probe_ping"]
    assert tools[0]["inputSchema"] == {"type": "object", "properties": {}}
    assert call["result"]["content"] == [{"type": "text", "text": "pong"}]
    assert unknown["error"]["code"] == -32601

    # exactly one record, appended on EOF-join
    raw = record_path.read_text()
    assert raw.endswith("\n") and len(raw.splitlines()) == 1
    rec = json.loads(raw)

    # planted env values and stub keychain bytes appear nowhere in the record
    assert "PLANTED" not in raw
    assert STUB_BYTES not in raw
    assert rec["env_values"]["CLAUDECODE"] == "1"
    assert {"API_KEY", "CODEX_API_KEY", "CLAUDE_TOKEN"} <= set(rec["env_names"])
    assert set(rec["env_values"]) == {"CLAUDECODE"}

    # the stub ran, not the real binary: exact bytes length and exact argv
    assert rec["keychain_read_exit"] == 0
    assert rec["keychain_read_bytes"] == len(STUB_BYTES)
    assert rec["keychain_absent_exit"] == 44
    assert calls.read_text().splitlines() == [
        "find-generic-password -s dopemux-mcp -a runner:w0-absent",
        "find-generic-password -s dopemux-mcp-probe -a probe -w",
    ]

    # python stub exits 3 -> cannot import dopemux
    assert rec["python_has_dopemux"] is False
    assert rec["cwd"] == str(tmp_path.resolve()) or rec["cwd"] == str(tmp_path)
    assert rec["git_toplevel"] is None  # tmp_path is not a git repo


def test_probe_records_git_toplevel_and_python_import_ok(tmp_path, stub_security):
    script, _calls = stub_security
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True, stdin=subprocess.DEVNULL,
                   env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path),
                        "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"})
    bindir = tmp_path / "bin"
    bindir.mkdir()
    _write_exec(bindir / "python", "#!/bin/sh\nexit 0\n")  # `import dopemux` works
    proc, record_path = _run_probe(tmp_path, script, {}, [], cwd=repo)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == ""  # no requests -> nothing on the MCP channel
    rec = json.loads(record_path.read_text())
    assert rec["python_has_dopemux"] is True
    assert Path(rec["git_toplevel"]).resolve() == repo.resolve()


def test_record_file_is_mode_0600(tmp_path, stub_security):
    script, _calls = stub_security
    proc, record_path = _run_probe(tmp_path, script, {}, [])
    assert proc.returncode == 0, proc.stderr
    assert stat.S_IMODE(record_path.stat().st_mode) == 0o600


def test_missing_argv_exits_nonzero_without_stdout(tmp_path, stub_security):
    script, _calls = stub_security
    proc = subprocess.run(
        [sys.executable, str(PROBE_PATH)],
        input="", capture_output=True, text=True, timeout=30,
        env={"PATH": "/usr/bin:/bin", SECURITY_ENV: str(script)},
    )
    assert proc.returncode != 0
    assert proc.stdout == ""

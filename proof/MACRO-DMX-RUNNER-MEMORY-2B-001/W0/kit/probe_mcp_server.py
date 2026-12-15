#!/usr/bin/env python3
"""W0 probe: a stdlib-only stdio MCP stub (MACRO-DMX-RUNNER-MEMORY-2B-001, W0A).

Usage: probe_mcp_server.py <record-file>

Answers initialize, notifications/initialized, tools/list and one tool,
`probe_ping` (returns "pong", takes no input). On each start it appends one JSON
record to <record-file> describing the environment the runner gave its MCP
child: working directory, git top-level, the filtered env (R05), whether
`python` on PATH can import dopemux, and the two keychain checks (R07).

Stdout is the MCP channel: only newline-delimited JSON-RPC goes there. Every
child process gets stdin closed and its stdout captured or discarded.
The checks run on a worker thread so `initialize` is answered at once; on stdin
EOF the worker is joined so the record is not lost.

Test seam (the only one): the `security` binary path defaults to
/usr/bin/security; DOPEMUX_W0_SECURITY_BIN overrides it. Tests always set it to
a stub. W0B never sets it.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import subprocess
import sys
import threading
from typing import Any, Dict, List, Optional, Union

RECORD_SCHEMA = "dopemux.runner_memory_2b.w0_probe_record.v1"
SECURITY_BIN_DEFAULT = "/usr/bin/security"
SECURITY_BIN_ENV = "DOPEMUX_W0_SECURITY_BIN"
CHECK_TIMEOUT_S = 5.0
FALLBACK_PROTOCOL = "2024-11-05"

# R05. The prefix regex is exactly the packet's. Denied substrings are compared
# case-insensitively, which is stricter than the packet's wording (intended).
_PREFIX_RE = re.compile(
    r"^(CLAUDE|CODEX|GROK|AGY|ANTIGRAVITY|GEMINI|COMMAND|CMD|OPENCODE|COPILOT|TERM_PROGRAM)"
)
_DENIED_SUBSTRINGS = ("TOKEN", "KEY", "SECRET", "PASSWORD", "AUTH", "CREDENTIAL")
_VALUE_RE = re.compile(r"[A-Za-z0-9._-]{0,32}")  # used with fullmatch: no `$` newline slip

CheckResult = Union[int, str]  # exit code, "timeout", or "error:<ExceptionClassName>"


def filter_env(env: Dict[str, str]) -> Dict[str, Any]:
    """The only place R05 is enforced. Names are always recorded; a value is
    recorded only when the key passes the prefix and denylist and the value
    passes the charset/length rule."""
    names = sorted(env)
    values: Dict[str, str] = {}
    for key in names:
        if not _PREFIX_RE.match(key):
            continue
        upper = key.upper()
        if any(bad in upper for bad in _DENIED_SUBSTRINGS):
            continue
        value = env[key]
        if _VALUE_RE.fullmatch(value) is None:
            continue
        values[key] = value
    return {"names": names, "values": values}


def security_bin() -> str:
    return os.environ.get(SECURITY_BIN_ENV) or SECURITY_BIN_DEFAULT


def _run(argv: List[str], *, capture_stdout: bool, timeout: float, cwd: Optional[str] = None):
    """Run a child with stdin closed. Returns the CompletedProcess, or the
    string "timeout", or "error:<ExceptionClassName>". subprocess.run kills the
    child on timeout."""
    try:
        return subprocess.run(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE if capture_stdout else subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            cwd=cwd,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "timeout"
    except Exception as exc:  # launch failure: record the class only, never a value
        return "error:" + type(exc).__name__


def keychain_absent_check(sec: str, timeout: float = CHECK_TIMEOUT_S) -> CheckResult:
    """R07 (a): lookup of an account that does not exist, no -w. Output
    discarded (stdout would hold item attributes if the item ever existed)."""
    res = _run(
        [sec, "find-generic-password", "-s", "dopemux-mcp", "-a", "runner:w0-absent"],
        capture_stdout=False,
        timeout=timeout,
    )
    return res if isinstance(res, str) else res.returncode


def keychain_read_check(sec: str, timeout: float = CHECK_TIMEOUT_S) -> Dict[str, Any]:
    """R07 (b): read of 2A's throwaway item with -w. Record the exit code and
    the byte length of stdout (stripped of its trailing newline, as 2A's
    KEYCHAIN_ACL_RESULT did); the bytes are dropped here and never logged."""
    res = _run(
        [sec, "find-generic-password", "-s", "dopemux-mcp-probe", "-a", "probe", "-w"],
        capture_stdout=True,
        timeout=timeout,
    )
    if isinstance(res, str):
        return {"exit": res, "bytes": None}
    length = len(res.stdout.strip())
    return {"exit": res.returncode, "bytes": length}


def _git_toplevel(cwd: str, timeout: float = CHECK_TIMEOUT_S) -> Union[str, None]:
    res = _run(["git", "rev-parse", "--show-toplevel"], capture_stdout=True, timeout=timeout, cwd=cwd)
    if isinstance(res, str):
        return res
    if res.returncode != 0:
        return None
    return res.stdout.decode("utf-8", "replace").strip() or None


def _python_has_dopemux(cwd: str, timeout: float = CHECK_TIMEOUT_S) -> Union[bool, str]:
    res = _run(["python", "-c", "import dopemux"], capture_stdout=False, timeout=timeout, cwd=cwd)
    if isinstance(res, str):
        return res
    return res.returncode == 0


def build_record() -> Dict[str, Any]:
    cwd = os.getcwd()
    env = filter_env(dict(os.environ))
    sec = security_bin()
    absent_exit = keychain_absent_check(sec)  # R07 (a) before (b)
    read = keychain_read_check(sec)
    return {
        "schema": RECORD_SCHEMA,
        "recorded_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "cwd": cwd,
        "git_toplevel": _git_toplevel(cwd),
        "env_names": env["names"],
        "env_values": env["values"],
        "python_has_dopemux": _python_has_dopemux(cwd),
        "keychain_absent_exit": absent_exit,
        "keychain_read_exit": read["exit"],
        "keychain_read_bytes": read["bytes"],
    }


def append_record(path: str, record: Dict[str, Any]) -> None:
    """One write, O_APPEND, file created with mode 0600."""
    data = (json.dumps(record, sort_keys=True) + "\n").encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)


def _worker(path: str) -> None:
    try:
        record = build_record()
    except Exception as exc:  # never let the worker die silently with no record
        record = {"schema": RECORD_SCHEMA, "probe_error": "error:" + type(exc).__name__}
    try:
        append_record(path, record)
    except Exception as exc:
        print("probe: could not write record: " + type(exc).__name__, file=sys.stderr)


# ------------------------------------------------------------------ JSON-RPC


def _reply(msg_id: Any, *, result: Any = None, error: Optional[Dict[str, Any]] = None) -> None:
    body: Dict[str, Any] = {"jsonrpc": "2.0", "id": msg_id}
    if error is not None:
        body["error"] = error
    else:
        body["result"] = result
    sys.stdout.write(json.dumps(body) + "\n")
    sys.stdout.flush()


def handle(msg: Any) -> None:
    if not isinstance(msg, dict) or "method" not in msg:
        return  # responses or garbage: nothing to answer
    method = msg["method"]
    if "id" not in msg:
        return  # notification: never answered
    msg_id = msg["id"]
    params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
    if method == "initialize":
        version = params.get("protocolVersion")
        _reply(
            msg_id,
            result={
                "protocolVersion": version if isinstance(version, str) else FALLBACK_PROTOCOL,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "w0-probe", "version": "0"},
            },
        )
    elif method == "ping":
        _reply(msg_id, result={})
    elif method == "tools/list":
        _reply(
            msg_id,
            result={
                "tools": [
                    {
                        "name": "probe_ping",
                        "description": "Returns 'pong'. Takes no input.",
                        "inputSchema": {"type": "object", "properties": {}},
                    }
                ]
            },
        )
    elif method == "tools/call":
        if params.get("name") == "probe_ping":
            _reply(msg_id, result={"content": [{"type": "text", "text": "pong"}]})
        else:
            _reply(msg_id, error={"code": -32602, "message": "unknown tool"})
    else:
        _reply(msg_id, error={"code": -32601, "message": "method not found"})


def main(argv: List[str]) -> int:
    if len(argv) < 2 or not argv[1]:
        print("usage: probe_mcp_server.py <record-file>", file=sys.stderr)
        return 2
    worker = threading.Thread(target=_worker, args=(argv[1],), name="w0-checks")
    worker.start()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        handle(msg)
    worker.join()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

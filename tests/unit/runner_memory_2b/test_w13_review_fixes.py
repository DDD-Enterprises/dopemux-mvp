"""W13: the two review findings on the memory bridge (Amendment 29).

P1: the bridge prepares its sidecar the way `dopemux mcp launch` does (starts a
stopped one, leaves an attach record), before discovery and before any token.
P2: home-level entries run the dopemux checkout's own launcher by absolute path.

No Docker, no network, no keychain and no real token: the launcher's collaborators
are replaced by fakes, and every repo and home is a pytest tmp_path.
"""

from __future__ import annotations

import contextlib
import importlib
import io
import json
import os
import shlex
import shutil
import stat
import subprocess
import tomllib
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

import pytest

from dopemux.commands import mcp_commands
from dopemux.mcp import http_stdio_bridge as bridge
from dopemux.mcp import launcher, runner_configs, runner_doctor
from dopemux.mcp.fleet_catalog import MCPFleetCatalogError

from dopemux.auth.runners import RUNNERS

# conftest replaces launcher.bridge_backend for every test; these tests want the real one.
REAL_BRIDGE_BACKEND = launcher.bridge_backend
REPO_ROOT = Path(__file__).resolve().parents[3]
LAUNCHER_SOURCE = REPO_ROOT / "scripts" / "runner" / "dopemux-run.sh"

INIT = {
    "jsonrpc": "2.0",
    "id": 7,
    "method": "initialize",
    "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}},
}


# ---------------------------------------------------------------------------
# P1: launcher.bridge_backend
# ---------------------------------------------------------------------------


@pytest.fixture
def prep(tmp_path, monkeypatch):
    """Fake collaborators of `launcher.bridge_backend`; `events` records the order."""
    runtime_dir = tmp_path / "runtime"
    runtime_dir.mkdir()
    events: List[str] = []
    backend = SimpleNamespace(name="backend")
    target = SimpleNamespace(runtime_dir=runtime_dir, identity=SimpleNamespace())

    def toplevel(base):
        events.append("toplevel")
        return tmp_path

    def build(root, service, *, catalog, registry_path=None):
        events.append(f"build:{service}")
        return target

    def ensure(tgt, *, wait_s, env=None, **_kw):
        events.append("ensure")
        return backend

    monkeypatch.setattr(launcher, "_git_toplevel", toplevel)
    monkeypatch.setattr(launcher, "build_target", build)
    monkeypatch.setattr(launcher, "_load_catalog", lambda root=None: {})
    monkeypatch.setattr(launcher, "_write_instance_marker", lambda tgt: events.append("marker"))
    monkeypatch.setattr(launcher, "ensure_backend", ensure)
    monkeypatch.setattr(launcher, "bridge_backend", REAL_BRIDGE_BACKEND)
    return SimpleNamespace(
        events=events,
        backend=backend,
        target=target,
        record=runtime_dir / "attached" / str(os.getpid()),
        cwd=tmp_path,
        monkeypatch=monkeypatch,
    )


def test_bridge_backend_prepares_in_launch_order_and_yields_the_backend(prep):
    with launcher.bridge_backend("dope-memory", cwd=prep.cwd, env={}) as backend:
        assert backend is prep.backend
        assert prep.record.is_file()  # attached for the whole session
        assert prep.events == ["toplevel", "build:dope-memory", "marker", "ensure"]

    assert not prep.record.exists()


def test_bridge_backend_detaches_when_the_session_body_fails(prep):
    with pytest.raises(RuntimeError):
        with launcher.bridge_backend("conport", cwd=prep.cwd, env={}):
            assert prep.record.is_file()
            raise RuntimeError("session failed")

    assert not prep.record.exists()


def test_bridge_backend_detaches_when_the_sidecar_cannot_start(prep):
    def refuse(tgt, **_kw):
        raise launcher.LaunchError("LAUNCH_START_FAILED", "run dopemux mcp doctor")

    prep.monkeypatch.setattr(launcher, "ensure_backend", refuse)

    with pytest.raises(launcher.LaunchError) as raised:
        with launcher.bridge_backend("conport", cwd=prep.cwd, env={}):
            pytest.fail("the body must not run after a refusal")

    assert raised.value.code == "LAUNCH_START_FAILED"
    assert not prep.record.exists()


def test_bridge_backend_turns_an_attach_oserror_into_a_launch_error(prep):
    def broken(runtime_dir):
        raise OSError("disk full")

    prep.monkeypatch.setattr(launcher, "attach", broken)

    with pytest.raises(launcher.LaunchError) as raised:
        with launcher.bridge_backend("conport", cwd=prep.cwd, env={}):
            pytest.fail("the body must not run after a refusal")

    assert raised.value.code == "LAUNCH_IO_ERROR"


def test_bridge_backend_refuses_a_cwd_outside_a_git_checkout(prep):
    prep.monkeypatch.setattr(launcher, "_git_toplevel", lambda base: None)

    with pytest.raises(launcher.LaunchError) as raised:
        with launcher.bridge_backend("conport", cwd=prep.cwd, env={}):
            pytest.fail("the body must not run after a refusal")

    assert raised.value.code == "LAUNCH_ROOT_NOT_GIT"
    assert prep.events == []  # nothing built, nothing started
    assert not prep.record.exists()


def test_bridge_backend_writes_nothing_to_stdout_while_preparing(prep, capsys):
    def noisy(tgt, **_kw):
        print("BUILD OUTPUT THAT MUST NOT REACH THE MCP CHANNEL")
        return prep.backend

    prep.monkeypatch.setattr(launcher, "ensure_backend", noisy)

    with launcher.bridge_backend("dope-memory", cwd=prep.cwd, env={}):
        pass

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "BUILD OUTPUT" in captured.err


def test_bridge_backend_honours_the_wait_environment(prep):
    seen: List[float] = []

    def ensure(tgt, *, wait_s, env=None, **_kw):
        seen.append(wait_s)
        return prep.backend

    prep.monkeypatch.setattr(launcher, "ensure_backend", ensure)

    with launcher.bridge_backend("dope-memory", cwd=prep.cwd, env={launcher.WAIT_ENV: "7"}):
        pass

    assert seen == [7.0]


# ---------------------------------------------------------------------------
# P1: the order inside the bridge
# ---------------------------------------------------------------------------


@pytest.fixture
def session(monkeypatch):
    """`http_stdio_bridge.main --server dope-memory` with every collaborator faked."""
    events: List[str] = []
    discovery = SimpleNamespace(base_url="http://127.0.0.1:1", ids={}, server="dope-memory")

    @contextlib.contextmanager
    def prepared(service, *, cwd, env=None):
        events.append("prepare")
        try:
            yield None
        finally:
            events.append("release")

    @contextlib.contextmanager
    def runtime(found):
        events.append("session")
        yield lambda: None

    def discover(server, start):
        events.append("discover")
        return discovery

    def token(principal):
        events.append("token")
        return "synthetic"

    monkeypatch.setattr(launcher, "bridge_backend", prepared)
    monkeypatch.setattr(bridge, "discover_profile", discover)
    monkeypatch.setattr(bridge, "runtime_session", runtime)
    monkeypatch.setattr(bridge, "get_token", token)
    monkeypatch.setattr(bridge, "_serve_streamable", lambda client, server, principal: events.append("serve") or 0)
    for spec in RUNNERS.values():
        for name, _required in spec.markers:
            monkeypatch.delenv(name, raising=False)
    return SimpleNamespace(events=events, monkeypatch=monkeypatch)


def _main(monkeypatch, capsys, messages=(INIT,)):
    monkeypatch.setattr("sys.stdin", io.StringIO("".join(json.dumps(m) + "\n" for m in messages)))
    capsys.readouterr()
    code = bridge.main(["--server", "dope-memory", "--principal", "runner:codex"])
    out = capsys.readouterr()
    return code, [json.loads(line) for line in out.out.splitlines() if line.strip()], out.err


def test_the_backend_is_ready_before_discovery_the_session_and_the_token(session, capsys):
    code, lines, _err = _main(session.monkeypatch, capsys)

    assert code == 0 and lines == []
    assert session.events == ["prepare", "discover", "session", "token", "serve", "release"]


def test_a_launch_refusal_fails_closed_with_its_code_and_never_reads_a_token(session, capsys):
    @contextlib.contextmanager
    def refusing(service, *, cwd, env=None):
        raise launcher.LaunchError("LAUNCH_IMAGE_BUILDING", "retry after /mcp reconnect all")
        yield  # pragma: no cover

    session.monkeypatch.setattr(launcher, "bridge_backend", refusing)

    code, lines, err = _main(session.monkeypatch, capsys)

    assert code == bridge.EXIT_STARTUP != 0
    assert "LAUNCH_IMAGE_BUILDING: retry after /mcp reconnect all" in err
    assert len(lines) == 1 and lines[0]["id"] == INIT["id"]
    assert "LAUNCH_IMAGE_BUILDING" in lines[0]["error"]["message"]
    assert session.events == []  # no discovery, no session, no token


def test_the_real_preparation_refuses_through_the_bridge_without_a_token(prep, session, capsys):
    session.monkeypatch.setattr(launcher, "bridge_backend", REAL_BRIDGE_BACKEND)

    def refuse(tgt, **_kw):
        raise launcher.LaunchError("LAUNCH_START_FAILED", "run dopemux mcp doctor")

    session.monkeypatch.setattr(launcher, "ensure_backend", refuse)

    code, lines, err = _main(session.monkeypatch, capsys)

    assert code == bridge.EXIT_STARTUP
    assert "LAUNCH_START_FAILED" in err and "LAUNCH_START_FAILED" in lines[0]["error"]["message"]
    assert "token" not in session.events and "discover" not in session.events
    assert not prep.record.exists()  # attached, then released on the refusal


def test_the_attach_record_lasts_the_whole_serve_and_goes_afterwards(prep, session, capsys):
    session.monkeypatch.setattr(launcher, "bridge_backend", REAL_BRIDGE_BACKEND)
    seen: List[bool] = []
    session.monkeypatch.setattr(
        bridge, "_serve_streamable", lambda client, server, principal: seen.append(prep.record.is_file()) or 0
    )

    code, _lines, _err = _main(session.monkeypatch, capsys)

    assert code == 0 and seen == [True]
    assert not prep.record.exists()


# ---------------------------------------------------------------------------
# P1: the bridge does not require a dopemux-rendered .mcp.json; `mcp launch` still does
# ---------------------------------------------------------------------------


def _git_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["git", "init", "-q"], cwd=path, check=True, capture_output=True,
        env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"},
    )
    return path.resolve()


def _mcp_json(root: Path, servers: Dict[str, Any]) -> None:
    (root / ".mcp.json").write_text(json.dumps({"mcpServers": servers}), encoding="utf-8")


def _bridge_entry(name: str) -> Dict[str, Any]:
    command, args = mcp_commands._memory_bridge_command(name, None)
    return {"type": "stdio", "command": command, "args": args}


@pytest.mark.parametrize(
    "servers",
    [
        None,  # no .mcp.json at all (a project opened by Grok or Copilot)
        {"dope-memory": {"type": "http", "url": "http://localhost:3120/mcp"}},  # URL entries
        {"dope-memory": {"type": "stdio", "command": "sh", "args": ["-c", "echo hi"]}},  # hand-written
    ],
)
def test_bridge_backend_does_not_require_a_dopemux_rendered_mcp_json(tmp_path, monkeypatch, servers):
    root = _git_repo(tmp_path / "proj")
    if servers is not None:
        _mcp_json(root, servers)
    seen: List[Path] = []
    runtime_dir = tmp_path / "runtime"
    runtime_dir.mkdir()

    def build(found_root, service, *, catalog, registry_path=None):
        seen.append(found_root)
        return SimpleNamespace(runtime_dir=runtime_dir, identity=SimpleNamespace())

    monkeypatch.setattr(launcher, "build_target", build)
    monkeypatch.setattr(launcher, "_load_catalog", lambda root=None: {})
    monkeypatch.setattr(launcher, "_write_instance_marker", lambda tgt: None)
    monkeypatch.setattr(launcher, "ensure_backend", lambda tgt, **_kw: "backend")
    monkeypatch.setattr(launcher, "bridge_backend", REAL_BRIDGE_BACKEND)

    with launcher.bridge_backend("dope-memory", cwd=root, env={}) as backend:
        assert backend == "backend"

    assert seen == [root]


def test_mcp_launch_still_refuses_a_bridge_entry(tmp_path):
    """W13 does not widen the launcher's own guard: `mcp launch` needs its launcher entry."""
    root = _git_repo(tmp_path / "proj")
    _mcp_json(root, {"conport": _bridge_entry("conport")})

    with pytest.raises(launcher.LaunchError) as raised:
        launcher.resolve_launch_root(None, cwd=root, service="conport")

    assert raised.value.code == "LAUNCH_MCP_JSON_NOT_MANAGED"


# ---------------------------------------------------------------------------
# P2: dopemux-run.sh --root
# ---------------------------------------------------------------------------

FAKE_PYTHON = """#!/bin/sh
printf 'ARGV=%s\\n' "$*"
printf 'ME=%s\\n' "$0"
printf 'PWD=%s\\n' "$(pwd -P)"
"""


def _exe(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


@pytest.fixture
def checkouts(tmp_path):
    """`product`: a git checkout with the launcher and a fake .venv; `proj`: another git repo with neither."""
    product = _git_repo(tmp_path / "product")
    target = product / "scripts" / "runner" / "dopemux-run.sh"
    target.parent.mkdir(parents=True)
    shutil.copy2(LAUNCHER_SOURCE, target)
    _exe(product / ".venv" / "bin" / "python", FAKE_PYTHON)
    return SimpleNamespace(product=product, proj=_git_repo(tmp_path / "proj"), plain=tmp_path / "plain", tmp=tmp_path)


def _run(cwd: Path, script: Path, args: List[str]) -> subprocess.CompletedProcess:
    cwd.mkdir(exist_ok=True)
    git_dir = str(Path(shutil.which("git") or "/usr/bin/git").parent)
    env = {"PATH": ":".join([git_dir, "/usr/bin", "/bin"]), "HOME": str(cwd.parent)}
    return subprocess.run([str(script), *args], cwd=cwd, env=env, capture_output=True, text=True, timeout=30)


def _facts(proc: subprocess.CompletedProcess) -> Dict[str, str]:
    return dict(line.split("=", 1) for line in proc.stdout.splitlines() if "=" in line)


TAIL = ["--fail-closed", "--", "-m", "dopemux.mcp.http_stdio_bridge", "--server", "dope-memory"]


def test_root_picks_that_checkouts_interpreter_while_pwd_stays_the_callers(checkouts):
    script = checkouts.product / "scripts" / "runner" / "dopemux-run.sh"

    proc = _run(checkouts.proj, script, ["--root", str(checkouts.product), *TAIL])

    assert proc.returncode == 0, proc.stderr
    facts = _facts(proc)
    assert os.path.realpath(facts["ME"]) == os.path.realpath(checkouts.product / ".venv" / "bin" / "python")
    assert os.path.realpath(facts["PWD"]) == os.path.realpath(checkouts.proj)
    assert facts["ARGV"] == "-m dopemux.mcp.http_stdio_bridge --server dope-memory"


def test_root_works_from_a_directory_that_is_not_a_git_checkout(checkouts):
    script = checkouts.product / "scripts" / "runner" / "dopemux-run.sh"

    proc = _run(checkouts.plain, script, ["--root", str(checkouts.product), *TAIL])

    assert proc.returncode == 0, proc.stderr
    assert os.path.realpath(_facts(proc)["PWD"]) == os.path.realpath(checkouts.plain)


def test_without_root_the_callers_own_checkout_is_used(checkouts):
    script = checkouts.product / "scripts" / "runner" / "dopemux-run.sh"

    inside = _run(checkouts.product, script, TAIL)
    elsewhere = _run(checkouts.proj, script, TAIL)

    assert inside.returncode == 0, inside.stderr
    assert os.path.realpath(_facts(inside)["ME"]) == os.path.realpath(checkouts.product / ".venv" / "bin" / "python")
    assert elsewhere.returncode == 2 and ".venv" in elsewhere.stderr  # proj has no interpreter of its own


def test_a_root_that_is_not_a_checkout_gives_up_by_mode(checkouts):
    script = checkouts.product / "scripts" / "runner" / "dopemux-run.sh"
    plain = checkouts.plain
    plain.mkdir()

    closed = _run(checkouts.proj, script, ["--root", str(plain), *TAIL])
    opened = _run(checkouts.proj, script, ["--root", str(plain), "--fail-open", *TAIL[1:]])

    assert closed.returncode == 2 and "--root" in closed.stderr and closed.stdout == ""
    assert opened.returncode == 0 and opened.stdout == "" and opened.stderr == ""


def test_a_root_without_a_value_is_a_usage_error(checkouts):
    script = checkouts.product / "scripts" / "runner" / "dopemux-run.sh"

    assert _run(checkouts.proj, script, ["--root"]).returncode == 64
    assert _run(checkouts.proj, script, ["--root", "", *TAIL]).returncode == 64


# ---------------------------------------------------------------------------
# P2: the home-level entry
# ---------------------------------------------------------------------------


@pytest.fixture
def catalog() -> Dict[str, Any]:
    return {
        "version": 1,
        "servers": {
            "conport": {"scope": "per_worktree", "transport": "sse"},
            "dope-memory": {"scope": "per_worktree", "transport": "http"},
        },
    }


@pytest.fixture
def home_env(tmp_path, monkeypatch):
    """(repo, home, product): a fake product checkout named by DOPEMUX_MVP_ROOT; the gate holds."""
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    home = tmp_path / "home"
    home.mkdir()
    product = tmp_path / "dopemux checkout"  # a space: the entry must quote it
    (product / "scripts" / "runner").mkdir(parents=True)
    (product / "compose.yml").write_text("services: {}\n")
    (product / "scripts" / "runner" / "dopemux-run.sh").write_text("#!/bin/sh\n")
    monkeypatch.setenv("DOPEMUX_MVP_ROOT", str(product))
    monkeypatch.delenv("DOPEMUX_PRODUCT_ROOT", raising=False)
    monkeypatch.setattr(
        mcp_commands,
        "evaluate_runner_memory_gate",
        lambda repo_path, runner: mcp_commands.RunnerMemoryGate((mcp_commands.GateCheck("fake", True, "fake"),)),
    )
    return SimpleNamespace(repo=repo, home=home, product=product)


def _launch_strings(runner: str, path: Path) -> List[str]:
    if runner == "grok":
        servers = tomllib.loads(path.read_text(encoding="utf-8"))["mcp_servers"]
    else:
        servers = json.loads(path.read_text(encoding="utf-8"))["mcpServers"]
    return [servers[name]["args"][1] for name in sorted(servers)]


@pytest.mark.parametrize("runner", ["grok", "commandcode", "copilot"])
def test_the_global_writer_renders_the_absolute_launcher_form(home_env, catalog, runner):
    summary = mcp_commands.write_home_config(runner, home_env.repo, home_env.home, True, catalog=catalog)

    launches = _launch_strings(runner, summary.path)
    expected = mcp_commands.memory_bridge_global_launch(home_env.product)
    assert launches == [expected, expected]
    words = shlex.split(expected)
    assert words[:4] == ["exec", str(home_env.product / "scripts" / "runner" / "dopemux-run.sh"), "--root", str(home_env.product)]
    assert words[4:] == ["--fail-closed", "--", "-m", "dopemux.mcp.http_stdio_bridge", "$@"]
    assert "git rev-parse" not in expected


def test_the_in_repo_renderers_keep_the_relative_launch_string(catalog):
    in_repo = ["-c", mcp_commands.MEMORY_BRIDGE_LAUNCH, "dopemux-run", "--server", "conport"]

    assert mcp_commands._memory_bridge_command("conport", None) == ("sh", in_repo)
    assert runner_configs.memory_bridge_entries("codex")["conport"][1][:2] == in_repo[:2]
    merged = runner_configs.merge_grok_config_toml("", catalog)
    assert mcp_commands.MEMORY_BRIDGE_LAUNCH in tomllib.loads(merged)["mcp_servers"]["conport"]["args"]
    claude = mcp_commands._render_claude_memory_bridge_entry("conport", {})
    assert claude["args"] == in_repo
    assert mcp_commands.MEMORY_BRIDGE_LAUNCH == (
        'exec "$(git rev-parse --show-toplevel)/scripts/runner/dopemux-run.sh" '
        '--fail-closed -- -m dopemux.mcp.http_stdio_bridge "$@"'
    )


@pytest.mark.parametrize("runner", ["grok", "commandcode", "copilot"])
@pytest.mark.parametrize("apply", [False, True])
def test_a_product_root_without_the_launcher_refuses_and_writes_nothing(home_env, catalog, runner, apply):
    (home_env.product / "scripts" / "runner" / "dopemux-run.sh").unlink()

    with pytest.raises(MCPFleetCatalogError, match="Nothing was written"):
        mcp_commands.write_home_config(runner, home_env.repo, home_env.home, apply, catalog=catalog)

    assert list(home_env.home.rglob("*")) == []


def test_an_unlocatable_product_root_refuses(home_env, catalog, monkeypatch):
    monkeypatch.setenv("DOPEMUX_MVP_ROOT", str(home_env.product / "missing"))
    # Patch the module object, not a string path: other tests pop `dopemux` from
    # sys.modules, after which "dopemux.mcp..." no longer resolves by attribute.
    monkeypatch.setattr(
        importlib.import_module("dopemux.mcp.docker_runtime"),
        "product_root",
        lambda: (_ for _ in ()).throw(FileNotFoundError("Cannot locate dopemux product root")),
    )

    with pytest.raises(MCPFleetCatalogError, match="Nothing was written"):
        mcp_commands.write_home_config("copilot", home_env.repo, home_env.home, True, catalog=catalog)


def test_global_launch_root_reads_only_its_own_form(tmp_path):
    root = tmp_path / "a b"
    launch = mcp_commands.memory_bridge_global_launch(root)

    assert mcp_commands.global_launch_root(launch) == root
    assert mcp_commands.global_launch_root(mcp_commands.MEMORY_BRIDGE_LAUNCH) is None
    assert mcp_commands.global_launch_root(launch.replace("--fail-closed", "--fail-open")) is None
    assert mcp_commands.global_launch_root(launch + " ; touch x") is None
    assert mcp_commands.global_launch_root(launch.replace(f"{shlex.quote(str(root))} --fail", "/elsewhere --fail")) is None
    assert mcp_commands.global_launch_root("exec 'unterminated") is None


# ---------------------------------------------------------------------------
# P2: the doctor knows both forms
# ---------------------------------------------------------------------------


def _codes(report) -> List[str]:
    return [finding.code for finding in report.findings if finding.code.startswith(("BRIDGE", "DRIFT", "DIRECT", "OWN", "SHARED"))]


@pytest.mark.parametrize("runner", ["grok", "commandcode", "copilot"])
def test_the_doctor_accepts_the_home_level_form_the_writer_produced(home_env, catalog, runner):
    mcp_commands.write_home_config(runner, home_env.repo, home_env.home, True, catalog=catalog)

    report = runner_doctor.inspect_runner(RUNNERS[runner], home_env.repo, home_env.home)

    assert _codes(report) == ["BRIDGE_OK", "BRIDGE_OK"]


def test_the_doctor_still_accepts_the_in_repo_form(home_env, catalog):
    path = home_env.repo / ".codex" / "config.toml"
    path.parent.mkdir()
    entries = runner_configs.memory_bridge_entries("codex")
    path.write_text(
        "".join(
            f"[mcp_servers.{name}]\ncommand = {json.dumps(command)}\nargs = {json.dumps(args)}\n\n"
            for name, (command, args) in entries.items()
        ),
        encoding="utf-8",
    )

    report = runner_doctor.inspect_runner(RUNNERS["codex"], home_env.repo, home_env.home)

    assert _codes(report) == ["BRIDGE_OK", "BRIDGE_OK"]


def test_the_doctor_flags_a_home_level_entry_whose_launcher_is_gone(home_env, catalog):
    mcp_commands.write_home_config("copilot", home_env.repo, home_env.home, True, catalog=catalog)
    (home_env.product / "scripts" / "runner" / "dopemux-run.sh").unlink()

    report = runner_doctor.inspect_runner(RUNNERS["copilot"], home_env.repo, home_env.home)

    assert _codes(report) == ["DRIFT", "DRIFT"]


def test_the_doctor_flags_a_home_level_entry_that_was_edited(home_env, catalog):
    summary = mcp_commands.write_home_config("copilot", home_env.repo, home_env.home, True, catalog=catalog)
    data = json.loads(summary.path.read_text(encoding="utf-8"))
    data["mcpServers"]["conport"]["args"].append("--extra")
    summary.path.write_text(json.dumps(data), encoding="utf-8")

    report = runner_doctor.inspect_runner(RUNNERS["copilot"], home_env.repo, home_env.home)

    assert sorted(_codes(report)) == ["BRIDGE_OK", "DRIFT"]

"""W14: the five review findings on a396924d1 (Amendment 31).

Every repo and home is a pytest tmp_path. No test reads a real runner config, the
keychain or the network, and the /health fetch is stubbed. Planted values are fake.
"""

from __future__ import annotations

import copy
import json
import os
import stat
import tomllib
from pathlib import Path
from typing import Any, Dict, Iterator, List, Tuple

import pytest
from click.testing import CliRunner

from dopemux import private_files
from dopemux.auth.runners import RUNNERS
from dopemux.commands import mcp_commands
from dopemux.commands.mcp_commands import write_home_config
from dopemux.mcp import config_repair, fleet_catalog, mcp_json, runner_configs, runner_doctor

REPO_ROOT = Path(__file__).resolve().parents[3]
LAUNCHER_REL = Path("scripts") / "runner" / "dopemux-run.sh"
MEMORY_SERVERS = ("conport", "dope-memory")
PLANTED = "PLANTED-CALLER-LABEL"


@pytest.fixture()
def umask_022() -> Iterator[None]:
    old = os.umask(0o022)
    try:
        yield
    finally:
        os.umask(old)


def _mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def _leftovers(directory: Path, keep: List[Path]) -> List[Path]:
    return sorted(p for p in directory.iterdir() if p not in keep)


# ---- findings 2 and 3: the shared private writer ---------------------------------------


@pytest.mark.parametrize("mode", [0o600, 0o644])
def test_replace_keeps_the_existing_mode(mode, tmp_path, umask_022):
    target = tmp_path / "settings.json"
    target.write_text("old")
    os.chmod(target, mode)

    private_files.write_text_private(target, "new")

    assert target.read_text() == "new"
    assert _mode(target) == mode
    assert _leftovers(tmp_path, [target]) == []


def test_a_new_file_is_private(tmp_path, umask_022):
    target = tmp_path / "fresh.json"
    private_files.write_text_private(target, "x")
    assert _mode(target) == 0o600
    assert _leftovers(tmp_path, [target]) == []


@pytest.mark.parametrize("mode", [0o600, 0o644])
def test_copy_carries_the_original_mode(mode, tmp_path, umask_022):
    source = tmp_path / "a.json"
    source.write_text("data")
    os.chmod(source, mode)
    backup = tmp_path / "a.json.bak"

    private_files.copy_preserving_mode(source, backup)

    assert backup.read_bytes() == b"data"
    assert _mode(backup) == mode
    assert _leftovers(tmp_path, [source, backup]) == []


def test_a_write_error_leaves_the_target_and_no_temp_file(tmp_path, monkeypatch, umask_022):
    target = tmp_path / "settings.json"
    target.write_text("old")
    os.chmod(target, 0o600)

    def boom(fd: int) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(private_files.os, "fsync", boom)
    with pytest.raises(OSError):
        private_files.write_text_private(target, "new")

    assert target.read_text() == "old"
    assert _mode(target) == 0o600
    assert _leftovers(tmp_path, [target]) == []


# ---- finding 2: the hook installer -----------------------------------------------------


@pytest.fixture()
def home(tmp_path, monkeypatch) -> Path:
    path = tmp_path / "home"
    path.mkdir()
    monkeypatch.setenv("HOME", str(path))
    monkeypatch.setattr(Path, "home", classmethod(lambda _cls: path))
    monkeypatch.chdir(tmp_path)
    return path


def _install_global(runner: str = "claude"):
    from dopemux.cli import cli

    return CliRunner().invoke(cli, ["runner-hooks", "install", "--runner", runner, "--global", "--apply"])


@pytest.mark.parametrize("mode", [0o600, 0o644])
def test_hook_install_keeps_settings_and_backup_modes(mode, home, umask_022):
    target = home / ".claude" / "settings.json"
    target.parent.mkdir()
    target.write_text(json.dumps({"model": "keep-me"}))
    os.chmod(target, mode)

    result = _install_global()

    assert result.exit_code == 0, result.output
    assert json.loads(target.read_text())["model"] == "keep-me"
    assert "hooks" in json.loads(target.read_text())
    backup = target.with_suffix(".json.bak")
    assert backup.read_text() == json.dumps({"model": "keep-me"})
    assert _mode(target) == mode
    assert _mode(backup) == mode
    assert _leftovers(target.parent, [target, backup]) == []


def test_hook_install_creates_a_new_settings_file_private(home, umask_022):
    result = _install_global()
    target = home / ".claude" / "settings.json"
    assert result.exit_code == 0, result.output
    assert _mode(target) == 0o600
    assert _leftovers(target.parent, [target]) == []


# ---- finding 3: the home-level config writer -------------------------------------------


@pytest.fixture()
def gated(tmp_path, monkeypatch) -> Tuple[Path, Path]:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".git").mkdir()
    fake_home = tmp_path / "fakehome"
    fake_home.mkdir()
    monkeypatch.setattr(
        mcp_commands,
        "evaluate_runner_memory_gate",
        lambda repo_path, runner: mcp_commands.RunnerMemoryGate((mcp_commands.GateCheck("fake", True, "fake"),)),
    )
    return repo, fake_home


@pytest.fixture()
def small_catalog() -> Dict[str, Any]:
    return {
        "version": 1,
        "servers": {
            "conport": {"scope": "per_worktree", "transport": "sse"},
            "dope-memory": {"scope": "per_worktree", "transport": "http"},
        },
    }


SEEDS = {
    "grok": '[mcp_servers.hand-added]\ncommand = "tool"\n',
    "copilot": json.dumps({"mcpServers": {"hand-added": {"command": "tool"}}}),
}


@pytest.mark.parametrize("runner", sorted(SEEDS))
@pytest.mark.parametrize("mode", [0o600, 0o644])
def test_home_config_keeps_mode_for_file_and_backup(runner, mode, gated, small_catalog, umask_022):
    repo, fake_home = gated
    path = mcp_commands.home_config_path(runner, repo, fake_home)
    path.parent.mkdir(parents=True)
    path.write_text(SEEDS[runner])
    os.chmod(path, mode)

    summary = write_home_config(runner, repo, fake_home, True, catalog=small_catalog)

    assert summary.applied and summary.backup is not None
    assert _mode(path) == mode
    assert _mode(summary.backup) == mode
    assert summary.backup.read_text() == SEEDS[runner]
    assert _leftovers(path.parent, [path, summary.backup]) == []
    if runner == "grok":
        assert set(tomllib.loads(path.read_text())["mcp_servers"]) >= {"hand-added", *MEMORY_SERVERS}
    else:
        assert set(json.loads(path.read_text())["mcpServers"]) >= {"hand-added", *MEMORY_SERVERS}


@pytest.mark.parametrize("runner", sorted(SEEDS))
def test_home_config_new_file_is_private_and_has_no_backup(runner, gated, small_catalog, umask_022):
    repo, fake_home = gated
    path = mcp_commands.home_config_path(runner, repo, fake_home)

    summary = write_home_config(runner, repo, fake_home, True, catalog=small_catalog)

    assert summary.applied and summary.backup is None
    assert _mode(path) == 0o600
    assert _leftovers(path.parent, [path]) == []


def test_home_config_json_bytes_match_the_old_writer(gated, small_catalog, tmp_path):
    repo, fake_home = gated
    path = mcp_commands.home_config_path("copilot", repo, fake_home)
    write_home_config("copilot", repo, fake_home, True, catalog=small_catalog)
    reference = tmp_path / "reference.json"
    mcp_commands._atomic_write_json(reference, json.loads(path.read_text()))
    assert path.read_bytes() == reference.read_bytes()


# ---- finding 1: repair and doctor keep the bridge --------------------------------------


def _catalog(route: str) -> Dict[str, Any]:
    catalog = copy.deepcopy(fleet_catalog.load_root_catalog(REPO_ROOT))
    catalog["claude_memory_route"] = route
    return catalog


@pytest.fixture()
def launcher_repo(tmp_path: Path) -> Path:
    root = tmp_path / "with-launcher"
    (root / LAUNCHER_REL).parent.mkdir(parents=True)
    (root / LAUNCHER_REL).write_text("#!/bin/sh\n")
    return root


def _alloc(worktree: str, names: List[str], catalog: Dict[str, Any], *, project_root: Any = None) -> Dict[str, int]:
    return {}


def _exports(worktree: str, project_root: str) -> Dict[str, str]:
    return {"DOPEMUX_WORKSPACE_ID": worktree}


def _plan(repo: Path, catalog: Dict[str, Any]):
    return config_repair.plan_repair(
        repo,
        catalog,
        dry_run=True,
        allocate_ports_fn=_alloc,
        project_env_exports_fn=_exports,
        global_claude_path=repo / "no-global-claude.json",
    )


def _mcp_changes(plan: Any) -> List[Dict[str, Any]]:
    return [c for c in plan.planned_changes if str(c.get("path", "")).endswith(".mcp.json")]


@pytest.mark.parametrize("route", ["bridge", "direct"])
def test_repair_of_a_freshly_rendered_mcp_json_is_a_no_op(route, launcher_repo):
    catalog = _catalog(route)
    names = [n for n in catalog["defaults"]["per_worktree"]]
    rendered = mcp_commands._build_local_mcp_json(names, catalog, repo_root=launcher_repo)
    (launcher_repo / ".mcp.json").write_text(json.dumps(rendered, indent=2) + "\n")
    if route == "bridge":
        assert rendered["mcpServers"]["conport"]["command"] == "sh"

    plan = _plan(launcher_repo, catalog)

    assert [c for c in _mcp_changes(plan) if c["service"] in MEMORY_SERVERS] == []
    assert plan._write_mcp is False


def test_repair_still_moves_launcher_entries_to_the_bridge(launcher_repo):
    catalog = _catalog("bridge")
    old = mcp_commands._build_local_mcp_json(MEMORY_SERVERS, _catalog("direct"), repo_root=launcher_repo)
    (launcher_repo / ".mcp.json").write_text(json.dumps(old))

    changes = _mcp_changes(_plan(launcher_repo, catalog))

    assert {c["service"] for c in changes} >= set(MEMORY_SERVERS)


def test_bridge_route_without_the_launcher_stays_direct(tmp_path):
    bare = tmp_path / "bare"
    bare.mkdir()
    entry = mcp_json.render_catalog_entry("conport", _catalog("bridge"), repo_root=bare)
    assert entry["args"] == ["mcp", "launch", "conport"]


def test_render_catalog_entry_keeps_the_render_fn_injection(launcher_repo):
    entry = mcp_json.render_catalog_entry(
        "conport", _catalog("bridge"), render_fn=lambda name, spec: {"type": "x"}, repo_root=launcher_repo
    )
    assert entry == {"type": "x"}


# ---- finding 4: missing memory entries -------------------------------------------------


GOOD = {"auth_mode": "log", "identity_required_writes": True, "auth_hash_file": "ok"}


def _stub_health(monkeypatch, bodies: Dict[str, Dict[str, Any]]) -> None:
    ports = {"DOPE_MEMORY_PORT": 43220, "CONPORT_HTTP_PORT": 43204}
    by_port = {43220: "dope-memory", 43204: "conport"}
    monkeypatch.setattr(mcp_commands, "_health_port", lambda repo_path, key: ports[key])
    monkeypatch.setattr(mcp_commands, "_fetch_health", lambda port: bodies[by_port[port]])


@pytest.fixture()
def bare(tmp_path) -> Tuple[Path, Path]:
    repo = tmp_path / "checkout"
    repo.mkdir()
    (repo / ".git").mkdir()
    fake_home = tmp_path / "fakehome"
    fake_home.mkdir()
    return repo, fake_home


def _codes(report: runner_doctor.RunnerReport) -> List[str]:
    return [f.code for f in report.findings]


@pytest.mark.parametrize("name", ["codex", "grok", "commandcode", "copilot"])
def test_other_runners_without_memory_entries_need_attention(name, bare):
    repo, fake_home = bare
    report = runner_doctor.inspect_runner(RUNNERS[name], repo, fake_home)
    assert _codes(report) == ["MEMORY_ENTRY_MISSING", "MEMORY_ENTRY_MISSING"]
    assert {f.entry for f in report.findings} == set(MEMORY_SERVERS)
    doctor = runner_doctor.DoctorReport((report,), {})
    assert doctor.status_of(name) == "ATTENTION"


def test_claude_is_expected_to_hold_entries_only_on_the_bridge_route(bare):
    repo, fake_home = bare
    direct = runner_doctor.inspect_runner(RUNNERS["claude"], repo, fake_home, claude_route="direct")
    bridge = runner_doctor.inspect_runner(RUNNERS["claude"], repo, fake_home, claude_route="bridge")
    assert direct.findings == ()
    assert _codes(bridge) == ["MEMORY_ENTRY_MISSING", "MEMORY_ENTRY_MISSING"]


def test_claude_with_one_entry_reports_only_the_other(bare):
    repo, fake_home = bare
    entries = runner_configs.memory_bridge_entries("claude", shared_file=True)
    command, args = entries["conport"]
    (repo / ".mcp.json").write_text(json.dumps({"mcpServers": {"conport": {"command": command, "args": list(args)}}}))
    report = runner_doctor.inspect_runner(RUNNERS["claude"], repo, fake_home, claude_route="bridge")
    missing = [f.entry for f in report.findings if f.code == "MEMORY_ENTRY_MISSING"]
    assert missing == ["dope-memory"]


def test_whole_doctor_flags_a_bare_checkout_and_leaves_out_of_scope_alone(bare, monkeypatch):
    repo, fake_home = bare
    _stub_health(monkeypatch, {"dope-memory": dict(GOOD), "conport": {**GOOD, "auth_principal_column": "ok"}})
    report = runner_doctor.run_runner_doctor(repo, fake_home)
    assert report.status_of("codex") == "ATTENTION"
    assert report.status_of("claude") == "ATTENTION"  # bundled catalog route is bridge
    scoped = [r for r in report.runners if r.runner in runner_doctor.OUT_OF_SCOPE_RUNNERS]
    assert [_codes(r) for r in scoped] == [["OUT_OF_SCOPE"], ["OUT_OF_SCOPE"]]


# ---- finding 5: unverified-call counts -------------------------------------------------


@pytest.mark.parametrize(
    "calls,total",
    [
        (7, 7),
        (0, None),
        ({"runner:claude": 3, "runner:codex": 4}, 7),
        ({"a": 2, "b": -5, "c": "9", "d": True, "e": None, "f": 1.5}, 2),
        ({}, None),
        ("many", None),
        (True, None),
        (-1, None),
    ],
)
def test_unverified_calls_accepts_an_integer_or_a_mapping(calls, total):
    state = runner_doctor._qualify("dope-memory", {**GOOD, "auth_unverified_calls": calls})
    assert state.unverified_calls == total
    assert ("UNVERIFIED_CALLS" in state.codes) is (total is not None)


def test_caller_labels_never_reach_text_or_json(bare, monkeypatch):
    repo, fake_home = bare
    body = {**GOOD, "auth_unverified_calls": {PLANTED: 5, "other": 2}}
    _stub_health(monkeypatch, {"dope-memory": body, "conport": {**GOOD, "auth_principal_column": "ok"}})
    report = runner_doctor.run_runner_doctor(repo, fake_home)
    text = runner_doctor.format_text(report)
    payload = json.dumps(runner_doctor.to_json_dict(report))
    assert PLANTED not in text and PLANTED not in payload
    assert "unverified_calls=7" in text
    assert json.loads(payload)["servers"]["dope-memory"]["unverified_calls"] == 7

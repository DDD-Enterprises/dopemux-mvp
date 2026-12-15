"""Amendment 38: the two review findings on d2505700d.

P1: the Grok, Command Code and Copilot memory renderers must honour the catalog's
``agents.<runner>`` exposure, as the Codex and OpenCode renderers already do.
P2: ``dopemux mcp doctor --runners`` must not abort when one runner's config path
cannot be worked out (Command Code refuses a non-ASCII checkout path).

Every repo and home is a pytest tmp_path. No test reads a real runner config, the
keychain or the network.
"""

from __future__ import annotations

import copy
import json
import tomllib
from pathlib import Path
from typing import Any, Dict

import pytest

from dopemux.auth.runners import RUNNERS
from dopemux.mcp import fleet_catalog, runner_configs, runner_doctor

REPO_ROOT = Path(__file__).resolve().parents[3]
MEMORY_SERVERS = ("conport", "dope-memory")
BRIDGE_RUNNERS = ("grok", "commandcode", "copilot")


@pytest.fixture()
def catalog() -> Dict[str, Any]:
    return copy.deepcopy(fleet_catalog.load_root_catalog(REPO_ROOT))


def _set(catalog: Dict[str, Any], server: str, runner: str, value: Any) -> Dict[str, Any]:
    catalog["servers"][server]["agents"][runner] = value
    return catalog


def _grok_names(catalog: Dict[str, Any], existing: str = "") -> set:
    merged = runner_configs.merge_grok_config_toml(existing, catalog)
    return set(tomllib.loads(merged).get("mcp_servers", {}))


def _json_names(runner: str, catalog: Dict[str, Any], existing: Dict[str, Any] | None = None) -> set:
    render = {
        "commandcode": runner_configs.render_commandcode_local_scope,
        "copilot": runner_configs.render_copilot_user_config,
    }[runner]
    return set(render(existing, catalog)["mcpServers"])


def _names(runner: str, catalog: Dict[str, Any]) -> set:
    return _grok_names(catalog) if runner == "grok" else _json_names(runner, catalog)


# ---- P1: exposure ------------------------------------------------------------------------


@pytest.mark.parametrize("runner", BRIDGE_RUNNERS)
def test_the_shipped_catalog_still_renders_both_memory_servers(runner, catalog):
    assert _names(runner, catalog) == set(MEMORY_SERVERS)


@pytest.mark.parametrize("runner", BRIDGE_RUNNERS)
def test_a_none_row_for_the_runner_drops_that_server(runner, catalog):
    _set(catalog, "conport", runner, "none")
    assert _names(runner, catalog) == {"dope-memory"}


@pytest.mark.parametrize("runner", BRIDGE_RUNNERS)
def test_a_read_plane_row_drops_the_write_capable_bridge_entry(runner, catalog):
    _set(catalog, "dope-memory", runner, "read-plane")
    assert _names(runner, catalog) == {"conport"}


@pytest.mark.parametrize("runner", BRIDGE_RUNNERS)
def test_a_matrix_without_a_row_for_the_runner_drops_that_server(runner, catalog):
    del catalog["servers"]["conport"]["agents"][runner]
    assert _names(runner, catalog) == {"dope-memory"}


@pytest.mark.parametrize("runner", BRIDGE_RUNNERS)
def test_a_whole_server_none_drops_that_server(runner, catalog):
    catalog["servers"]["dope-memory"]["agents"] = "none"
    assert _names(runner, catalog) == {"conport"}


@pytest.mark.parametrize("runner", BRIDGE_RUNNERS)
def test_a_row_for_another_runner_does_not_affect_this_one(runner, catalog):
    other = next(r for r in BRIDGE_RUNNERS if r != runner)
    _set(catalog, "conport", other, "none")
    assert _names(runner, catalog) == set(MEMORY_SERVERS)


def test_regenerating_grok_removes_an_entry_the_catalog_no_longer_allows(catalog):
    before = runner_configs.merge_grok_config_toml("", catalog)
    _set(catalog, "conport", "grok", "none")
    assert _grok_names(catalog, before) == {"dope-memory"}


def test_the_grok_parity_check_reports_a_region_the_catalog_no_longer_allows(tmp_path, catalog, monkeypatch):
    monkeypatch.setattr(
        runner_configs.mcp_commands, "memory_launch_root_for_repo", lambda repo_path: None
    )
    (tmp_path / ".grok").mkdir()
    (tmp_path / ".grok" / "config.toml").write_text(
        runner_configs.merge_grok_config_toml("", catalog), encoding="utf-8"
    )
    assert runner_configs.validate_runner_config_parity(tmp_path, catalog) == []
    _set(catalog, "conport", "grok", "none")
    assert runner_configs.validate_runner_config_parity(tmp_path, catalog) != []


@pytest.mark.parametrize("runner", ("commandcode", "copilot"))
def test_regenerating_a_json_file_removes_a_disallowed_memory_entry_and_keeps_the_rest(runner, catalog):
    existing = {
        "theme": "dark",
        "mcpServers": {
            "conport": {"command": "old-bridge", "args": []},
            "other": {"command": "keep-me", "args": []},
        },
    }
    snapshot = json.loads(json.dumps(existing))
    _set(catalog, "conport", runner, "none")
    render = {
        "commandcode": runner_configs.render_commandcode_local_scope,
        "copilot": runner_configs.render_copilot_user_config,
    }[runner]
    rendered = render(existing, catalog)
    assert set(rendered["mcpServers"]) == {"other", "dope-memory"}
    assert rendered["theme"] == "dark"
    assert existing == snapshot  # not mutated


@pytest.mark.parametrize("runner", ("commandcode", "copilot"))
def test_a_server_absent_from_the_catalog_keeps_todays_behaviour(runner):
    existing = {"mcpServers": {"conport": {"command": "hand", "args": []}}}
    small = {"servers": {"dope-memory": {}}}
    assert _json_names(runner, small, existing) == {"conport", "dope-memory"}


# ---- P2: doctor survives an unknown config path ------------------------------------------


@pytest.fixture()
def non_ascii_repo(tmp_path) -> Path:
    repo = tmp_path / "prøject"
    repo.mkdir()
    (repo / ".git").mkdir()
    return repo


@pytest.fixture()
def home(tmp_path) -> Path:
    path = tmp_path / "fakehome"
    path.mkdir()
    return path


def test_inspect_runner_reports_an_unknown_path_instead_of_raising(non_ascii_repo, home):
    report = runner_doctor.inspect_runner(RUNNERS["commandcode"], non_ascii_repo, home)
    codes = [f.code for f in report.findings]
    assert codes == ["CONFIG_PATH_UNKNOWN"]
    assert runner_doctor.DoctorReport((report,)).status_of("commandcode") == "ATTENTION"


def test_the_unknown_path_finding_is_listed_and_printed(non_ascii_repo, home):
    report = runner_doctor.DoctorReport(
        (runner_doctor.inspect_runner(RUNNERS["commandcode"], non_ascii_repo, home),)
    )
    assert "CONFIG_PATH_UNKNOWN" in runner_doctor.FINDING_CODES
    assert "CONFIG_PATH_UNKNOWN" in runner_doctor.format_text(report)


def test_the_whole_doctor_still_reports_every_runner(non_ascii_repo, home, monkeypatch):
    monkeypatch.setattr(runner_doctor, "read_server_auth_state", lambda repo: {})
    report = runner_doctor.run_runner_doctor(non_ascii_repo, home)
    names = [r.runner for r in report.runners]
    assert set(RUNNERS) <= set(names)
    grok = next(r for r in report.runners if r.runner == "grok")
    assert "MEMORY_ENTRY_MISSING" in [f.code for f in grok.findings]


# ---- P1 end to end: the writers -----------------------------------------------------------


LAUNCHER_REL = Path("scripts") / "runner" / "dopemux-run.sh"


@pytest.fixture()
def writer_env(tmp_path, monkeypatch):
    """(repo, home): a repo with its own launcher, a temporary home; every gate holds."""
    from dopemux.commands import mcp_commands

    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    (repo / LAUNCHER_REL).parent.mkdir(parents=True)
    (repo / LAUNCHER_REL).write_text("#!/bin/sh\n", encoding="utf-8")
    home = tmp_path / "home"
    home.mkdir()
    ok = mcp_commands.RunnerMemoryGate((mcp_commands.GateCheck("fake", True, "fake"),))
    monkeypatch.setattr(mcp_commands, "evaluate_runner_memory_gate", lambda repo_path, runner: ok)
    monkeypatch.setattr(mcp_commands, "evaluate_codex_memory_gate", lambda repo_path: ok)
    monkeypatch.setattr(mcp_commands, "get_repo_root", lambda fallback_cwd=False, **_kw: str(repo))
    monkeypatch.setenv("DOPEMUX_MVP_ROOT", str(repo))
    monkeypatch.delenv("DOPEMUX_PRODUCT_ROOT", raising=False)
    return repo, home


def _on_disk(runner: str, path: Path) -> set:
    if runner == "grok":
        return set(tomllib.loads(path.read_text(encoding="utf-8")).get("mcp_servers", {}))
    return set(json.loads(path.read_text(encoding="utf-8"))["mcpServers"])


@pytest.mark.parametrize("runner", BRIDGE_RUNNERS)
def test_the_home_writer_removes_an_entry_the_catalog_no_longer_allows(runner, writer_env, catalog):
    from dopemux.commands import mcp_commands

    repo, home = writer_env
    first = mcp_commands.write_home_config(runner, repo, home, True, catalog=catalog)
    assert _on_disk(runner, first.path) >= set(MEMORY_SERVERS)

    _set(catalog, "conport", runner, "none")
    preview = mcp_commands.write_home_config(runner, repo, home, False, catalog=catalog)
    assert "conport" in preview.entries  # the dry run names the removal
    applied = mcp_commands.write_home_config(runner, repo, home, True, catalog=catalog)

    assert applied.applied is True
    assert "conport" in applied.entries
    assert "conport" not in _on_disk(runner, applied.path)
    assert "dope-memory" in _on_disk(runner, applied.path)


def test_the_in_repo_grok_write_removes_an_entry_the_catalog_no_longer_allows(writer_env, catalog, tmp_path):
    from dopemux.commands import mcp_commands

    repo, _home = writer_env
    grok = repo / ".grok" / "config.toml"
    mcp_commands._apply_in_repo_agent_configs(catalog, tmp_path / "out1", ("grok",))
    assert _on_disk("grok", grok) == set(MEMORY_SERVERS)

    _set(catalog, "conport", "grok", "none")
    mcp_commands._apply_in_repo_agent_configs(catalog, tmp_path / "out2", ("grok",))
    assert _on_disk("grok", grok) == {"dope-memory"}


# ---- doctor reads the catalog's exposure (operator: "fix it") -----------------------------


def _grok_own_file(repo: Path) -> None:
    both = {"servers": {name: {} for name in MEMORY_SERVERS}}
    path = repo / ".grok" / "config.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(runner_configs.merge_grok_config_toml("", both), encoding="utf-8")


def _memory_codes(report: runner_doctor.RunnerReport) -> Dict[str, list]:
    found: Dict[str, list] = {}
    for f in report.findings:
        if f.entry in MEMORY_SERVERS or f.code == "MEMORY_ENTRY_MISSING":
            found.setdefault(f.entry, []).append(f.code)
    return found


@pytest.fixture()
def doctor_repo(tmp_path) -> Path:
    repo = tmp_path / "doctor-repo"
    (repo / ".git").mkdir(parents=True)
    return repo


def test_without_a_catalog_the_doctor_keeps_todays_expectation(doctor_repo, home):
    _grok_own_file(doctor_repo)
    report = runner_doctor.inspect_runner(RUNNERS["grok"], doctor_repo, home)
    assert _memory_codes(report) == {"conport": ["BRIDGE_OK"], "dope-memory": ["BRIDGE_OK"]}


def test_a_leftover_entry_the_catalog_withholds_is_flagged_not_bridge_ok(doctor_repo, home):
    _grok_own_file(doctor_repo)
    report = runner_doctor.inspect_runner(
        RUNNERS["grok"], doctor_repo, home, allowed=frozenset({"dope-memory"})
    )
    assert _memory_codes(report) == {"conport": ["EXPOSURE_DENIED"], "dope-memory": ["BRIDGE_OK"]}
    assert runner_doctor.DoctorReport((report,)).status_of("grok") == "ATTENTION"


def test_a_withheld_server_with_no_entry_is_not_called_missing(doctor_repo, home):
    report = runner_doctor.inspect_runner(
        RUNNERS["grok"], doctor_repo, home, allowed=frozenset({"dope-memory"})
    )
    missing = [f.entry for f in report.findings if f.code == "MEMORY_ENTRY_MISSING"]
    assert missing == ["dope-memory"]


def test_a_withheld_entry_in_a_shared_file_is_flagged_too(doctor_repo, home):
    shared = {"mcpServers": {"conport": {"type": "http", "url": "http://localhost:43204/mcp"}}}
    (doctor_repo / ".mcp.json").write_text(json.dumps(shared), encoding="utf-8")
    report = runner_doctor.inspect_runner(
        RUNNERS["grok"], doctor_repo, home, allowed=frozenset({"dope-memory"})
    )
    assert "EXPOSURE_DENIED" in _memory_codes(report)["conport"]


def test_the_exposure_finding_is_listed_and_printed(doctor_repo, home):
    _grok_own_file(doctor_repo)
    report = runner_doctor.DoctorReport(
        (runner_doctor.inspect_runner(RUNNERS["grok"], doctor_repo, home, allowed=frozenset()),)
    )
    assert "EXPOSURE_DENIED" in runner_doctor.FINDING_CODES
    assert "EXPOSURE_DENIED" in runner_doctor.format_text(report)


def test_the_whole_doctor_reads_exposure_from_the_repo_catalog(doctor_repo, home, catalog, monkeypatch):
    import yaml

    _set(catalog, "conport", "grok", "none")
    (doctor_repo / "mcp_catalog.yaml").write_text(yaml.safe_dump(catalog), encoding="utf-8")
    _grok_own_file(doctor_repo)
    monkeypatch.setattr(runner_doctor, "read_server_auth_state", lambda repo: {})

    report = runner_doctor.run_runner_doctor(doctor_repo, home)

    grok = next(r for r in report.runners if r.runner == "grok")
    assert _memory_codes(grok)["conport"] == ["EXPOSURE_DENIED"]
    codex = next(r for r in report.runners if r.runner == "codex")
    assert "EXPOSURE_DENIED" not in [f.code for f in codex.findings]

"""W15: the two review findings on f678e7d41 (Amendment 34).

Every repo, checkout and home is a pytest tmp_path. No test reads a real runner
config, the keychain or the network. Planted values are fake.
"""

from __future__ import annotations

import json
import shutil
import tomllib
from pathlib import Path
from typing import Any, Dict, List, Optional

import click
import pytest

from dopemux.auth.runners import RUNNERS
from dopemux.commands import mcp_commands
from dopemux.mcp import docker_runtime, fleet_catalog, runner_configs, runner_doctor

REPO_ROOT = Path(__file__).resolve().parents[3]
LAUNCHER_REL = Path("scripts") / "runner" / "dopemux-run.sh"
PLANTED = "PLANTED-SECRET-VALUE"
MEMORY_SERVERS = ("conport", "dope-memory")


# ---- fixtures ----------------------------------------------------------------------------


def _make_checkout(root: Path, *, launcher: bool) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "compose.yml").write_text("services: {}\n", encoding="utf-8")
    if launcher:
        script = root / LAUNCHER_REL
        script.parent.mkdir(parents=True, exist_ok=True)
        script.write_text("#!/bin/sh\n", encoding="utf-8")
    return root


@pytest.fixture()
def checkout(tmp_path, monkeypatch) -> Path:
    """A fake dopemux checkout that has the launcher, found through DOPEMUX_MVP_ROOT."""
    root = _make_checkout(tmp_path / "dopemux-checkout", launcher=True)
    monkeypatch.setenv("DOPEMUX_MVP_ROOT", str(root))
    monkeypatch.delenv("DOPEMUX_PRODUCT_ROOT", raising=False)
    return root


def _project(tmp_path: Path, name: str, *, launcher: bool) -> Path:
    repo = tmp_path / name
    repo.mkdir()
    (repo / ".git").mkdir()
    shutil.copy(REPO_ROOT / "mcp_catalog.yaml", repo / "mcp_catalog.yaml")
    if launcher:
        script = repo / LAUNCHER_REL
        script.parent.mkdir(parents=True)
        script.write_text("#!/bin/sh\n", encoding="utf-8")
    return repo


@pytest.fixture()
def project(tmp_path) -> Path:
    """An ordinary git project: no scripts/runner/dopemux-run.sh."""
    return _project(tmp_path, "project", launcher=False)


@pytest.fixture()
def launcher_project(tmp_path) -> Path:
    return _project(tmp_path, "has-launcher", launcher=True)


@pytest.fixture()
def home(tmp_path) -> Path:
    path = tmp_path / "fakehome"
    path.mkdir()
    return path


@pytest.fixture()
def catalog() -> Dict[str, Any]:
    return fleet_catalog.load_root_catalog(REPO_ROOT)


def _apply(monkeypatch, repo: Path, catalog: Dict[str, Any], out: Path, runners=("codex", "grok")) -> None:
    ok = mcp_commands.RunnerMemoryGate((mcp_commands.GateCheck("fake", True, "fake"),))
    monkeypatch.setattr(mcp_commands, "get_repo_root", lambda fallback_cwd=False, **_kw: str(repo))
    monkeypatch.setattr(mcp_commands, "evaluate_codex_memory_gate", lambda repo_path: ok)
    monkeypatch.setattr(mcp_commands, "evaluate_runner_memory_gate", lambda repo_path, runner: ok)
    mcp_commands._apply_in_repo_agent_configs(catalog, out, tuple(runners))


def _memory_commands(path: Path) -> Dict[str, str]:
    servers = tomllib.loads(path.read_text(encoding="utf-8"))["mcp_servers"]
    return {name: servers[name]["args"][1] for name in MEMORY_SERVERS}


# ---- finding 1: the launch root of a target repository ----------------------------------


def test_helper_keeps_the_checkout_relative_form_when_the_repo_has_the_launcher(launcher_project, checkout):
    assert mcp_commands.memory_launch_root_for_repo(launcher_project) is None


def test_this_checkout_has_the_launcher():
    assert mcp_commands.memory_launch_root_for_repo(REPO_ROOT) is None


def test_helper_names_the_dopemux_checkout_for_a_repo_without_the_launcher(project, checkout):
    assert mcp_commands.memory_launch_root_for_repo(project) == checkout


def test_helper_refuses_when_no_checkout_with_a_launcher_is_found(project, tmp_path, monkeypatch):
    bare = _make_checkout(tmp_path / "no-launcher", launcher=False)
    monkeypatch.setattr(docker_runtime, "product_root", lambda: bare)
    with pytest.raises(fleet_catalog.MCPFleetCatalogError, match="does not exist"):
        mcp_commands.memory_launch_root_for_repo(project)


def test_in_repo_entries_of_an_ordinary_project_use_the_global_form(project, home, checkout, catalog, tmp_path, monkeypatch):
    _apply(monkeypatch, project, catalog, tmp_path / "out")

    for path in (project / ".codex" / "config.toml", project / ".grok" / "config.toml"):
        launches = _memory_commands(path)
        assert set(launches) == set(MEMORY_SERVERS)
        for launch in launches.values():
            assert launch == mcp_commands.memory_bridge_global_launch(checkout)
            assert mcp_commands.global_launch_root(launch) == checkout
            assert (checkout / LAUNCHER_REL).is_file()
            assert "git rev-parse" not in launch


def test_the_codex_region_check_passes_on_the_written_global_form(project, checkout, catalog, tmp_path, monkeypatch):
    _apply(monkeypatch, project, catalog, tmp_path / "out")
    assert fleet_catalog.validate_codex_config_toml_parity(project) == []


def test_the_grok_parity_check_passes_on_the_written_global_form(project, checkout, catalog, tmp_path, monkeypatch):
    _apply(monkeypatch, project, catalog, tmp_path / "out")
    assert runner_configs.validate_runner_config_parity(project, catalog) == []


def test_the_region_check_reports_instead_of_raising_when_the_helper_refuses(
    project, checkout, catalog, tmp_path, monkeypatch
):
    _apply(monkeypatch, project, catalog, tmp_path / "out")
    bare = _make_checkout(tmp_path / "no-launcher", launcher=False)
    monkeypatch.setattr(docker_runtime, "product_root", lambda: bare)

    codex = fleet_catalog.validate_codex_config_toml_parity(project)
    grok = runner_configs.validate_runner_config_parity(project, catalog)

    assert codex and "does not match" in codex[0]
    assert grok and "does not match" in grok[0]


def test_the_doctor_calls_the_written_entries_bridge_ok(project, home, checkout, catalog, tmp_path, monkeypatch):
    _apply(monkeypatch, project, catalog, tmp_path / "out")
    for name in ("codex", "grok"):
        report = runner_doctor.inspect_runner(RUNNERS[name], project, home)
        own = [f for f in report.findings if f.path in (".codex/config.toml", ".grok/config.toml")]
        assert [f.code for f in own] == ["BRIDGE_OK", "BRIDGE_OK"], (name, report.findings)


def test_the_codex_preview_in_the_output_dir_uses_the_global_form(project, checkout, catalog, tmp_path, monkeypatch):
    out = tmp_path / "out"
    preview = out / "codex" / "config.toml"
    preview.parent.mkdir(parents=True)
    preview.write_text(fleet_catalog.render_codex_config_fragment(catalog), encoding="utf-8")

    _apply(monkeypatch, project, catalog, out)

    assert set(_memory_commands(preview).values()) == {mcp_commands.memory_bridge_global_launch(checkout)}


def test_a_refusal_writes_nothing_in_the_repo(project, catalog, tmp_path, monkeypatch):
    bare = _make_checkout(tmp_path / "no-launcher", launcher=False)
    monkeypatch.setattr(docker_runtime, "product_root", lambda: bare)

    with pytest.raises(click.ClickException, match="Nothing was written"):
        _apply(monkeypatch, project, catalog, tmp_path / "out")

    assert not (project / ".codex").exists()
    assert not (project / ".grok").exists()
    assert not (project / "opencode.jsonc").exists()


def test_a_repo_with_the_launcher_is_byte_identical_to_the_unthreaded_render(
    launcher_project, checkout, catalog, tmp_path, monkeypatch
):
    _apply(monkeypatch, launcher_project, catalog, tmp_path / "out")

    codex = (launcher_project / ".codex" / "config.toml").read_text(encoding="utf-8")
    grok = (launcher_project / ".grok" / "config.toml").read_text(encoding="utf-8")
    assert codex == fleet_catalog.merge_codex_config_toml(None, catalog, released_only=True)
    assert grok == runner_configs.merge_grok_config_toml("", catalog)
    for path in (launcher_project / ".codex" / "config.toml", launcher_project / ".grok" / "config.toml"):
        assert set(_memory_commands(path).values()) == {mcp_commands.MEMORY_BRIDGE_LAUNCH}
        assert "--root" not in path.read_text(encoding="utf-8")


def test_the_default_global_root_leaves_every_renderer_unchanged(catalog):
    assert fleet_catalog.render_codex_config_fragment(catalog, global_root=None) == (
        fleet_catalog.render_codex_config_fragment(catalog)
    )
    assert fleet_catalog.render_codex_managed_region(catalog, released_only=True, global_root=None) == (
        fleet_catalog.render_codex_managed_region(catalog, released_only=True)
    )
    assert fleet_catalog.merge_codex_config_toml(None, catalog, released_only=True, global_root=None) == (
        fleet_catalog.merge_codex_config_toml(None, catalog, released_only=True)
    )


# ---- finding 2: Grok's own entries outrank the shared files -----------------------------


@pytest.fixture()
def repo(tmp_path) -> Path:
    root = tmp_path / "checkout-of-project"
    root.mkdir()
    (root / ".git").mkdir()
    return root


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


SMALL_CATALOG: Dict[str, Any] = {"servers": {"conport": {}, "dope-memory": {}}}


def _own_grok(repo: Path, names=MEMORY_SERVERS) -> None:
    catalog = {"servers": {name: {} for name in names}}
    _write(repo / ".grok" / "config.toml", runner_configs.merge_grok_config_toml("", catalog))


def _shared_direct(path: Path, extra: Optional[Dict[str, Any]] = None) -> None:
    entries = {
        "conport": {"type": "http", "url": "http://localhost:43204/mcp"},
        "dope-memory": {"type": "http", "url": "http://localhost:43220/mcp"},
    }
    for name in entries:
        entries[name].update(extra or {})
    _write(path, json.dumps({"mcpServers": entries}))


def _codes(report: runner_doctor.RunnerReport, path: Optional[str] = None) -> List[str]:
    return [f.code for f in report.findings if path is None or f.path == path]


def _status(report: runner_doctor.RunnerReport) -> str:
    return runner_doctor.DoctorReport((report,)).status_of(report.runner)


def test_grok_own_bridge_entries_make_a_shared_direct_entry_overridden(repo, home):
    _own_grok(repo)
    _shared_direct(repo / ".mcp.json")

    report = runner_doctor.inspect_runner(RUNNERS["grok"], repo, home)

    assert _codes(report, ".grok/config.toml") == ["BRIDGE_OK", "BRIDGE_OK"]
    assert _codes(report, ".mcp.json") == ["OVERRIDDEN_BY_OWN", "OVERRIDDEN_BY_OWN"]
    assert "DIRECT_HTTP" not in _codes(report)
    assert _status(report) == "OK"


def test_the_home_level_shared_file_is_overridden_too(repo, home):
    _own_grok(repo)
    _shared_direct(home / ".claude.json")

    report = runner_doctor.inspect_runner(RUNNERS["grok"], repo, home)

    assert _codes(report, "~/.claude.json") == ["OVERRIDDEN_BY_OWN", "OVERRIDDEN_BY_OWN"]
    assert _status(report) == "OK"


def test_a_home_grok_file_overrides_a_shared_entry(repo, home):
    _write(home / ".grok" / "config.toml", runner_configs.merge_grok_config_toml("", SMALL_CATALOG))
    _shared_direct(repo / ".mcp.json")

    report = runner_doctor.inspect_runner(RUNNERS["grok"], repo, home)

    assert _codes(report, ".mcp.json") == ["OVERRIDDEN_BY_OWN", "OVERRIDDEN_BY_OWN"]
    assert _status(report) == "OK"


def test_only_the_names_grok_has_of_its_own_are_overridden(repo, home):
    _own_grok(repo, names=("conport",))
    _shared_direct(repo / ".mcp.json")

    report = runner_doctor.inspect_runner(RUNNERS["grok"], repo, home)

    shared = [(f.entry, f.code) for f in report.findings if f.path == ".mcp.json"]
    assert shared == [("conport", "OVERRIDDEN_BY_OWN"), ("dope-memory", "DIRECT_HTTP")]
    assert "SHADOWED_BY_SHARED" in _codes(report)
    assert _status(report) == "ATTENTION"


def test_stale_port_and_missing_interpreter_are_not_reported_for_an_overridden_entry(repo, home):
    _own_grok(repo)
    _write(
        repo / ".mcp.json",
        json.dumps(
            {
                "mcpServers": {
                    "conport": {"type": "http", "url": "http://localhost:7890/mcp"},
                    "dope-memory": {"command": "/nonexistent/interpreter-w15", "args": ["--port", ":7890"]},
                }
            }
        ),
    )

    report = runner_doctor.inspect_runner(RUNNERS["grok"], repo, home)

    assert _codes(report, ".mcp.json") == ["OVERRIDDEN_BY_OWN", "OVERRIDDEN_BY_OWN"]
    assert _status(report) == "OK"


def test_a_literal_secret_in_an_overridden_shared_entry_is_still_reported(repo, home):
    _own_grok(repo)
    _shared_direct(repo / ".mcp.json", extra={"headers": {"Authorization": PLANTED}})

    report = runner_doctor.inspect_runner(RUNNERS["grok"], repo, home)

    assert _codes(report, ".mcp.json").count("LITERAL_SECRET") == 2
    assert _codes(report, ".mcp.json").count("OVERRIDDEN_BY_OWN") == 2
    assert _status(report) == "ATTENTION"
    assert PLANTED not in json.dumps(runner_doctor.to_json_dict(runner_doctor.DoctorReport((report,))))


def test_a_literal_secret_in_a_non_overridden_name_is_still_reported(repo, home):
    _own_grok(repo)
    _write(
        repo / ".mcp.json",
        json.dumps({"mcpServers": {"other": {"url": "http://x/mcp", "headers": {"Authorization": PLANTED}}}}),
    )

    report = runner_doctor.inspect_runner(RUNNERS["grok"], repo, home)

    assert "LITERAL_SECRET" in _codes(report, ".mcp.json")
    assert _status(report) == "ATTENTION"


def test_an_unparseable_own_file_keeps_todays_behaviour(repo, home):
    _own_grok(repo)
    _write(home / ".grok" / "config.toml", "this is = = not toml [")
    _shared_direct(repo / ".mcp.json")

    report = runner_doctor.inspect_runner(RUNNERS["grok"], repo, home)

    assert "OVERRIDDEN_BY_OWN" not in _codes(report)
    assert _codes(report, ".mcp.json") == ["DIRECT_HTTP", "DIRECT_HTTP"]
    assert "UNPARSEABLE" in _codes(report)
    assert _status(report) == "ATTENTION"


def test_an_own_entry_that_is_not_a_table_does_not_override(repo, home):
    _write(repo / ".grok" / "config.toml", 'mcp_servers = { conport = "nope" }\n')
    _shared_direct(repo / ".mcp.json")

    report = runner_doctor.inspect_runner(RUNNERS["grok"], repo, home)

    assert "OVERRIDDEN_BY_OWN" not in _codes(report)


def test_the_other_runners_are_unchanged(repo, home):
    _shared_direct(repo / ".mcp.json")
    report = runner_doctor.inspect_runner(RUNNERS["claude"], repo, home)
    assert "OVERRIDDEN_BY_OWN" not in _codes(report)
    assert _codes(report, ".mcp.json") == ["DIRECT_HTTP", "DIRECT_HTTP"]


def test_the_new_code_is_listed_and_printed(repo, home):
    _own_grok(repo)
    _shared_direct(repo / ".mcp.json")
    report = runner_doctor.DoctorReport((runner_doctor.inspect_runner(RUNNERS["grok"], repo, home),))

    assert "OVERRIDDEN_BY_OWN" in runner_doctor.FINDING_CODES
    assert "OVERRIDDEN_BY_OWN" in runner_doctor.format_text(report)
    codes = [f["code"] for f in runner_doctor.to_json_dict(report)["runners"][0]["findings"]]
    assert "OVERRIDDEN_BY_OWN" in codes

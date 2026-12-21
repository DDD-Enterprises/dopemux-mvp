"""W07: `generate --runner` and `--global` (plan Task 7, rows C14, T01-T06).

Every test uses a temporary home and obviously fake values. Nothing reads a real
runner config, the keychain or the network; the memory gate is replaced by a fake.
"""

from __future__ import annotations

import json
import tomllib
from pathlib import Path
from typing import Any, Dict, Tuple

import pytest
from click.testing import CliRunner

from dopemux.auth.runners import RUNNERS
from dopemux.commands import mcp_commands
from dopemux.mcp.fleet_catalog import MCPFleetCatalogError
from dopemux.commands.mcp_commands import ChangeSummary, write_home_config
from dopemux.mcp.runner_configs import commandcode_slug

PLANTED = "PLANTED-SECRET-VALUE"
MEMORY_SERVERS = {"conport", "dope-memory"}


@pytest.fixture()
def catalog() -> Dict[str, Any]:
    return {
        "version": 1,
        "servers": {
            "conport": {"scope": "per_worktree", "transport": "sse"},
            "dope-memory": {"scope": "per_worktree", "transport": "http"},
            "pal-stdio": {"scope": "singleton", "transport": "stdio", "command": "pal"},
        },
    }


@pytest.fixture()
def env(tmp_path, monkeypatch) -> Tuple[Path, Path]:
    """(repo, home): a fake checkout and a temporary home; the gate holds."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".git").mkdir()
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(
        mcp_commands,
        "evaluate_runner_memory_gate",
        lambda repo_path, runner: mcp_commands.RunnerMemoryGate(
            (mcp_commands.GateCheck("fake", True, "fake"),)
        ),
    )
    monkeypatch.setattr(mcp_commands, "get_repo_root", lambda fallback_cwd=False, **_kw: str(repo))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    return repo, home


def _target(runner: str, repo: Path, home: Path) -> Path:
    if runner == "grok":
        return home / ".grok" / "config.toml"
    if runner == "copilot":
        return home / ".copilot" / "mcp-config.json"
    return home / ".commandcode" / "projects" / commandcode_slug(repo.resolve()) / "mcp.json"


def _seed(runner: str, repo: Path, home: Path) -> Path:
    path = _target(runner, repo, home)
    path.parent.mkdir(parents=True, exist_ok=True)
    if runner == "grok":
        path.write_text(
            f'theme = "keep-me"\n\n[mcp_servers.hand-added]\ncommand = "tool"\nargs = ["{PLANTED}"]\n',
            encoding="utf-8",
        )
    else:
        path.write_text(
            json.dumps({"mcpServers": {"hand-added": {"command": "tool", "env": {"TOKEN": PLANTED}}}}),
            encoding="utf-8",
        )
    return path


def _names(runner: str, path: Path) -> set:
    if runner == "grok":
        return set(tomllib.loads(path.read_text(encoding="utf-8"))["mcp_servers"])
    return set(json.loads(path.read_text(encoding="utf-8"))["mcpServers"])


RUNNERS_WITH_HOME = ["grok", "commandcode", "copilot"]


@pytest.mark.parametrize("runner", RUNNERS_WITH_HOME)
def test_dry_run_is_the_default_and_writes_nothing(env, catalog, runner):
    repo, home = env
    seeded = _seed(runner, repo, home)
    before = seeded.read_bytes()

    summary = write_home_config(runner, repo, home, False, catalog=catalog)

    assert isinstance(summary, ChangeSummary)
    assert summary.applied is False
    assert summary.path == seeded
    assert summary.backup is None
    assert set(summary.entries) == MEMORY_SERVERS
    assert seeded.read_bytes() == before
    assert [p for p in seeded.parent.iterdir()] == [seeded]


@pytest.mark.parametrize("runner", RUNNERS_WITH_HOME)
def test_dry_run_prints_entry_names_and_no_values(env, catalog, monkeypatch, runner):
    repo, home = env
    _seed(runner, repo, home)
    monkeypatch.setattr(mcp_commands, "_load_catalog", lambda *a, **k: catalog)

    result = CliRunner().invoke(mcp_commands.mcp_generate_cmd, ["--runner", runner, "--global"])

    assert result.exit_code == 0, result.output
    for name in MEMORY_SERVERS:
        assert name in result.output
    assert PLANTED not in result.output
    assert "dopemux-run" not in result.output  # no command or argument values
    assert "Dry-run" in result.output or "dry-run" in result.output


@pytest.mark.parametrize("runner", RUNNERS_WITH_HOME)
def test_apply_makes_a_backup_then_writes_atomically(env, catalog, monkeypatch, runner):
    repo, home = env
    seeded = _seed(runner, repo, home)
    before = seeded.read_bytes()
    events = []
    real_backup = mcp_commands._backup_path
    monkeypatch.setattr(
        mcp_commands, "_backup_path", lambda p: events.append("backup") or real_backup(p)
    )
    real_replace = Path.replace
    monkeypatch.setattr(
        Path, "replace", lambda self, target: events.append("replace") or real_replace(self, target)
    )

    summary = write_home_config(runner, repo, home, True, catalog=catalog)

    assert summary.applied is True
    assert summary.backup is not None and summary.backup.read_bytes() == before
    assert events.index("backup") < events.index("replace")
    assert MEMORY_SERVERS <= _names(runner, seeded)
    assert not list(seeded.parent.glob("*.tmp"))


@pytest.mark.parametrize("runner", RUNNERS_WITH_HOME)
def test_hand_added_entries_survive_apply(env, catalog, runner):
    repo, home = env
    seeded = _seed(runner, repo, home)

    write_home_config(runner, repo, home, True, catalog=catalog)

    assert "hand-added" in _names(runner, seeded)
    text = seeded.read_text(encoding="utf-8")
    assert PLANTED in text
    if runner == "grok":
        assert 'theme = "keep-me"' in text


@pytest.mark.parametrize("runner", RUNNERS_WITH_HOME)
def test_unparseable_file_refuses_and_writes_nothing(env, catalog, runner):
    repo, home = env
    path = _target(runner, repo, home)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{ not valid [[[", encoding="utf-8")

    with pytest.raises(MCPFleetCatalogError) as caught:
        write_home_config(runner, repo, home, True, catalog=catalog)

    assert "nothing was written" in str(caught.value)
    assert path.read_text(encoding="utf-8") == "{ not valid [[["
    assert [p for p in path.parent.iterdir()] == [path]


def test_global_without_runner_is_a_usage_error(env):
    result = CliRunner().invoke(mcp_commands.mcp_generate_cmd, ["--global"])

    assert result.exit_code == 2
    assert "--runner" in result.output


@pytest.mark.parametrize("runner", ["agy", "opencode"])
def test_out_of_scope_runner_is_a_usage_error(env, runner):
    for extra in (["--global"], ["--agent-matrix"]):
        result = CliRunner().invoke(mcp_commands.mcp_generate_cmd, ["--runner", runner, *extra])

        assert result.exit_code == 2, result.output
        assert "C14" in result.output
        assert runner in result.output


def test_gate_failure_writes_nothing_and_names_the_check(env, catalog, monkeypatch):
    repo, home = env
    seeded = _seed("grok", repo, home)
    before = seeded.read_bytes()
    monkeypatch.setattr(
        mcp_commands,
        "evaluate_runner_memory_gate",
        lambda repo_path, runner: mcp_commands.RunnerMemoryGate(
            (mcp_commands.GateCheck("principal-isolation:grok", False, "gate check 3 (principal isolation) grok: blocked"),)
        ),
    )

    summary = write_home_config("grok", repo, home, True, catalog=catalog)

    assert summary.applied is False
    assert summary.backup is None
    assert any("gate check 3" in failure for failure in summary.failures)
    assert seeded.read_bytes() == before
    assert [p for p in seeded.parent.iterdir()] == [seeded]


def test_blocked_runner_generate_writes_preview_only_naming_the_failed_check(env, catalog, monkeypatch, tmp_path):
    """T-W07-GATE (Amendment 11, ruling 2) on the in-repo path."""
    repo, home = env
    monkeypatch.setattr(mcp_commands, "_load_catalog", lambda *a, **k: catalog)
    monkeypatch.setattr(
        mcp_commands,
        "evaluate_runner_memory_gate",
        lambda repo_path, runner: mcp_commands.RunnerMemoryGate(
            (mcp_commands.GateCheck("principal-isolation:grok", False, "gate check 3 (principal isolation) grok: blocked"),)
        ),
    )
    out = tmp_path / "out"

    result = CliRunner().invoke(
        mcp_commands.mcp_generate_cmd,
        ["--agent-matrix", "--apply", "--output-dir", str(out), "--runner", "grok"],
    )

    assert result.exit_code == 0, result.output
    assert not (repo / ".grok" / "config.toml").exists()
    assert (out / "grok" / "config.toml").is_file()
    assert "gate check 3 (principal isolation) grok" in result.output


def test_runner_grok_in_repo_writes_when_the_gate_holds(env, catalog, monkeypatch, tmp_path):
    repo, home = env
    monkeypatch.setattr(mcp_commands, "_load_catalog", lambda *a, **k: catalog)
    out = tmp_path / "out"

    result = CliRunner().invoke(
        mcp_commands.mcp_generate_cmd,
        ["--agent-matrix", "--apply", "--output-dir", str(out), "--runner", "grok"],
    )

    assert result.exit_code == 0, result.output
    servers = tomllib.loads((repo / ".grok" / "config.toml").read_text())["mcp_servers"]
    assert set(servers) == MEMORY_SERVERS
    assert not (repo / ".codex" / "config.toml").exists()  # only the named runner


def test_apply_runners_default_to_codex(monkeypatch, tmp_path, catalog):
    calls = []
    monkeypatch.setattr(mcp_commands, "_load_catalog", lambda *a, **k: catalog)
    monkeypatch.setattr(
        mcp_commands, "_apply_in_repo_agent_configs", lambda cat, out, runners=("codex",): calls.append(tuple(runners))
    )

    for extra in ([], ["--runner", "grok", "--runner", "codex"]):
        result = CliRunner().invoke(
            mcp_commands.mcp_generate_cmd,
            ["--agent-matrix", "--apply", "--output-dir", str(tmp_path / "o"), *extra],
        )
        assert result.exit_code == 0, result.output

    assert calls == [("codex",), ("grok", "codex")]


def test_runner_without_global_needs_agent_matrix(env):
    result = CliRunner().invoke(mcp_commands.mcp_generate_cmd, ["--runner", "grok"])

    assert result.exit_code == 2
    assert "--agent-matrix" in result.output


def test_global_runner_without_home_writer_is_a_usage_error(env):
    result = CliRunner().invoke(mcp_commands.mcp_generate_cmd, ["--runner", "codex", "--global"])

    assert result.exit_code == 2
    assert "codex" in result.output


def test_global_apply_cli_writes_into_the_temporary_home(env, catalog, monkeypatch):
    repo, home = env
    monkeypatch.setattr(mcp_commands, "_load_catalog", lambda *a, **k: catalog)

    result = CliRunner().invoke(
        mcp_commands.mcp_generate_cmd, ["--runner", "copilot", "--global", "--apply"]
    )

    assert result.exit_code == 0, result.output
    path = home / ".copilot" / "mcp-config.json"
    assert set(json.loads(path.read_text())["mcpServers"]) == MEMORY_SERVERS

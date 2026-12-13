"""W05: Grok and Command Code memory renderers (plan Task 5, rows C18, C20, C22, C25).

Pure renderers: every file lives under pytest's tmp_path; no test reads a real
runner config, the keychain or the network.
"""

from __future__ import annotations

import json
import tomllib
from pathlib import Path
from typing import Any, Dict

import pytest

from dopemux.auth.runners import RUNNERS, RunnerSpec
from dopemux.commands import mcp_commands
from dopemux.mcp import runner_configs
from dopemux.mcp.fleet_catalog import MCPFleetCatalogError
from dopemux.mcp.runner_configs import (
    commandcode_slug,
    memory_bridge_entries,
    merge_grok_config_toml,
    render_commandcode_local_scope,
    validate_runner_config_parity,
)

BEGIN = "# BEGIN dopemux-managed mcp_servers"
END = "# END dopemux-managed mcp_servers"
MEMORY_SERVERS = ("conport", "dope-memory")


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


def _grok_servers(text: str) -> Dict[str, Any]:
    return tomllib.loads(text).get("mcp_servers", {})


@pytest.mark.parametrize("runner", ["grok", "commandcode", "copilot", "codex"])
def test_own_file_entry_always_has_its_principal(runner):
    entries = memory_bridge_entries(runner)

    assert set(entries) == set(MEMORY_SERVERS)
    for server, (command, args) in entries.items():
        assert command == "sh"
        assert args[args.index("--server") + 1] == server
        assert args[args.index("--principal") + 1] == RUNNERS[runner].principal


@pytest.mark.parametrize("runner", ["grok", "commandcode", "copilot", "codex", "claude"])
def test_shared_file_entry_has_no_principal(runner):
    entries = memory_bridge_entries(runner, shared_file=True)

    assert set(entries) == set(MEMORY_SERVERS)
    for _server, (_command, args) in entries.items():
        assert "--principal" not in args


def test_entries_match_the_launcher_command_exactly():
    for server, (command, args) in memory_bridge_entries("grok").items():
        assert (command, args) == mcp_commands._memory_bridge_command(server, "runner:grok")


def test_unknown_runner_is_refused():
    with pytest.raises(KeyError):
        memory_bridge_entries("opencode")


_SLUG_FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "commandcode_slugs.json").read_text(encoding="utf-8")
)


@pytest.mark.parametrize(
    "case", _SLUG_FIXTURE["cases"], ids=lambda c: repr(c["input"])[:40]
)
def test_commandcode_slug_matches_upstream_slugify(case):
    """Expected values were produced by the real @sindresorhus/slugify (Amendment 13)."""
    assert commandcode_slug(case["input"]) == case["slug"]


def test_commandcode_slug_of_a_worktree_path_has_one_dash_before_worktrees():
    slug = commandcode_slug(Path("/Users/dev/code/dopemux-mvp/.worktrees/runner-memory-2b-r2"))

    assert slug == "users-dev-code-dopemux-mvp-worktrees-runner-memory-2b-r2"


def test_commandcode_slug_refuses_a_non_ascii_path():
    with pytest.raises(MCPFleetCatalogError, match="UNKNOWN"):
        commandcode_slug(Path("/x/Café"))


def test_merge_grok_writes_marked_region_with_principal_and_no_import_switch(catalog):
    merged = merge_grok_config_toml("", catalog)

    assert BEGIN in merged and END in merged
    assert "compat" not in merged
    servers = _grok_servers(merged)
    assert set(servers) == set(MEMORY_SERVERS)
    for name, table in servers.items():
        assert (table["command"], table["args"]) == memory_bridge_entries("grok")[name]
    assert merge_grok_config_toml(merged, catalog) == merged  # idempotent


def test_merge_grok_keeps_hand_added_servers_and_comments(catalog):
    existing = (
        "# my own note\n"
        'model = "x"\n'
        "\n"
        "[mcp_servers.mine]  # hand added\n"
        'command = "echo"\n'
    )

    merged = merge_grok_config_toml(existing, catalog)

    assert "# my own note" in merged
    assert "# hand added" in merged
    assert 'model = "x"' in merged
    assert set(_grok_servers(merged)) == {"mine", *MEMORY_SERVERS}
    # a second run replaces only the managed region
    again = merge_grok_config_toml(merged, catalog)
    assert again == merged


def test_merge_grok_rejects_a_hand_authored_conport_table(catalog):
    existing = '[mcp_servers.conport]\ncommand = "evil"\n'

    with pytest.raises(MCPFleetCatalogError):
        merge_grok_config_toml(existing, catalog)

    managed = merge_grok_config_toml("", catalog)
    with pytest.raises(MCPFleetCatalogError):
        merge_grok_config_toml(managed + '\n[mcp_servers.dope-memory]\ncommand = "evil"\n', catalog)


def test_merge_grok_refuses_malformed_toml_and_writes_nothing(tmp_path, catalog):
    target = tmp_path / "config.toml"
    original = "[mcp_servers.mine\ncommand = \n"
    target.write_text(original)

    with pytest.raises(MCPFleetCatalogError):
        target.write_text(merge_grok_config_toml(target.read_text(), catalog))

    assert target.read_text() == original


def test_blocked_runner_renders_preview_only_naming_the_failed_check(monkeypatch, tmp_path):
    # The pure renderer still gives a preview-shaped entry for a runner the gate
    # blocks; the gate (not the renderer) is what refuses the in-repo write and
    # names the failed check. The write path is W11's, so nothing is written here.
    blocked = RunnerSpec("blocked-fixture", "runner:blocked-fixture", (), "blocked")
    monkeypatch.setitem(RUNNERS, "blocked-fixture", blocked)

    preview = memory_bridge_entries("blocked-fixture")
    gate = mcp_commands.evaluate_runner_memory_gate(tmp_path, "blocked-fixture")

    assert all("--principal" in args for _c, args in preview.values())
    assert not gate.ok
    assert any("principal isolation" in failure for failure in gate.failures)
    assert not (tmp_path / ".grok" / "config.toml").exists()


def test_commandcode_local_scope_keeps_other_servers_and_owns_only_memory(catalog):
    existing = {
        "mcpServers": {"mine": {"command": "echo"}, "conport": {"command": "stale"}},
        "other": 1,
    }

    rendered = render_commandcode_local_scope(existing, catalog)

    assert rendered["other"] == 1
    assert rendered["mcpServers"]["mine"] == {"command": "echo"}
    for name, (command, args) in memory_bridge_entries("commandcode").items():
        assert rendered["mcpServers"][name] == {"command": command, "args": args}
    assert existing["mcpServers"]["conport"] == {"command": "stale"}  # input not mutated
    assert json.dumps(render_commandcode_local_scope(None, catalog))  # None starts empty


def _grok_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / ".grok").mkdir(parents=True)
    # A repo with the launcher renders the checkout-relative form this test compares.
    (repo / "scripts" / "runner").mkdir(parents=True)
    (repo / "scripts" / "runner" / "dopemux-run.sh").write_text("#!/bin/sh\n")
    return repo


def test_parity_reports_drift_in_grok_config(tmp_path, catalog):
    repo = _grok_repo(tmp_path)
    path = repo / ".grok" / "config.toml"
    path.write_text(merge_grok_config_toml("", catalog))
    assert validate_runner_config_parity(repo, catalog) == []

    path.write_text(path.read_text().replace('"--principal"', '"--other"'))

    errors = validate_runner_config_parity(repo, catalog)
    assert errors and all(".grok/config.toml" in error for error in errors)


def test_parity_reports_hand_authored_memory_table_outside_the_region(tmp_path, catalog):
    repo = _grok_repo(tmp_path)
    path = repo / ".grok" / "config.toml"
    path.write_text(merge_grok_config_toml("", catalog) + '\n[mcp_servers.conport]\ncommand = "x"\n')

    assert validate_runner_config_parity(repo, catalog)


def test_parity_passes_while_grok_config_is_absent(tmp_path, catalog):
    repo = tmp_path / "repo"
    repo.mkdir()

    assert validate_runner_config_parity(repo, catalog) == []
    assert not (repo / ".grok" / "config.toml").exists()


def test_module_exposes_no_writer():
    assert not hasattr(runner_configs, "write_home_config")

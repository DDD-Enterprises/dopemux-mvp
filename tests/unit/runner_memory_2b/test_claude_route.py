"""W11: `claude_memory_route` catalog key, honoured by `_render_local_entry` (plan Task 11).

The default stays `direct`, so the tracked `.mcp.json` does not change here; the
flip to `bridge` is a separate commit. The route is read from the catalog only,
never from keychain or server state. No test reads a real runner config, the
keychain or the network.
"""

from __future__ import annotations

import copy
import json
import inspect
from pathlib import Path
from typing import Any, Dict

import click
import pytest

from dopemux.auth.runners import RUNNERS
from dopemux.commands import mcp_commands
from dopemux.mcp import fleet_catalog, http_stdio_bridge

REPO_ROOT = Path(__file__).resolve().parents[3]
LAUNCHER_REL = Path("scripts") / "runner" / "dopemux-run.sh"
MEMORY_SERVERS = ("conport", "dope-memory")


def _catalog(route: Any = None) -> Dict[str, Any]:
    catalog = copy.deepcopy(fleet_catalog.load_root_catalog(REPO_ROOT))
    if route is not None:
        catalog["claude_memory_route"] = route
    return catalog


@pytest.fixture()
def launcher_repo(tmp_path: Path) -> Path:
    root = tmp_path / "with-launcher"
    (root / LAUNCHER_REL).parent.mkdir(parents=True)
    (root / LAUNCHER_REL).write_text("#!/bin/sh\n")
    return root


@pytest.fixture()
def bare_repo(tmp_path: Path) -> Path:
    root = tmp_path / "other-repo"
    root.mkdir()
    return root


def test_default_catalog_route_is_bridge():
    assert _catalog().get("claude_memory_route", "direct") == "bridge"
    assert mcp_commands._claude_memory_route(_catalog()) == "bridge"


def test_direct_route_renders_as_today(launcher_repo):
    catalog = _catalog("direct")
    names = list(catalog["defaults"]["per_worktree"])

    with_repo = mcp_commands._build_local_mcp_json(names, catalog, repo_root=launcher_repo)
    without = mcp_commands._build_local_mcp_json(names, _catalog(), repo_root=None)

    assert with_repo == without
    for name in MEMORY_SERVERS:
        assert with_repo["mcpServers"][name]["args"] == ["mcp", "launch", name]


def test_bridge_route_entry_has_no_principal(launcher_repo):
    catalog = _catalog("bridge")

    local = mcp_commands._build_local_mcp_json(
        list(MEMORY_SERVERS), catalog, repo_root=launcher_repo
    )["mcpServers"]

    parser = http_stdio_bridge.build_parser()
    for name in MEMORY_SERVERS:
        entry = local[name]
        assert entry["command"] == "sh"
        assert entry["args"][:3] == ["-c", mcp_commands.MEMORY_BRIDGE_LAUNCH, "dopemux-run"]
        assert entry["args"][3:] == ["--server", name]
        assert "--principal" not in entry["args"]
        assert "env" not in entry and "url" not in entry
        parsed = parser.parse_args(entry["args"][3:])
        assert parsed.server == name
        assert parsed.principal is None


def test_the_shared_bridge_entry_function_renders_no_principal():
    catalog = _catalog()
    for name in MEMORY_SERVERS:
        entry = mcp_commands._render_claude_memory_bridge_entry(name, catalog["servers"][name])
        assert "--principal" not in entry["args"]
        assert entry["args"] == ["-c", mcp_commands.MEMORY_BRIDGE_LAUNCH, "dopemux-run", "--server", name]


def test_bridge_route_applies_only_where_the_launcher_exists(bare_repo, launcher_repo):
    catalog = _catalog("bridge")
    names = list(MEMORY_SERVERS)

    other = mcp_commands._build_local_mcp_json(names, catalog, repo_root=bare_repo)["mcpServers"]
    unknown = mcp_commands._build_local_mcp_json(names, catalog)["mcpServers"]
    here = mcp_commands._build_local_mcp_json(names, catalog, repo_root=launcher_repo)["mcpServers"]

    for name in names:
        assert other[name]["args"] == ["mcp", "launch", name]
        assert unknown[name]["args"] == ["mcp", "launch", name]
        assert here[name]["command"] == "sh"


def test_the_real_checkout_has_the_launcher_the_bridge_route_needs():
    assert (REPO_ROOT / LAUNCHER_REL).is_file()


def test_task_orchestrator_entry_is_unchanged(launcher_repo):
    direct = mcp_commands._build_local_mcp_json(
        ["task-orchestrator"], _catalog("direct"), repo_root=launcher_repo
    )
    bridge = mcp_commands._build_local_mcp_json(
        ["task-orchestrator"], _catalog("bridge"), repo_root=launcher_repo
    )

    assert bridge == direct
    assert direct["mcpServers"]["task-orchestrator"]["args"] == ["mcp", "launch", "task-orchestrator"]


@pytest.mark.parametrize("bad", ["Bridge", "", "both", None, True, 1])
def test_an_unknown_route_value_is_refused(bad, launcher_repo):
    catalog = _catalog()
    catalog["claude_memory_route"] = bad

    with pytest.raises(click.ClickException, match="claude_memory_route"):
        mcp_commands._build_local_mcp_json(list(MEMORY_SERVERS), catalog, repo_root=launcher_repo)


def test_the_route_does_not_depend_on_keychain_or_server_state(launcher_repo, monkeypatch):
    def boom(*_a, **_k):
        raise AssertionError("route rendering must not touch keychain or servers")

    monkeypatch.setattr(mcp_commands, "get_token", boom)
    monkeypatch.setattr(mcp_commands, "_fetch_health", boom)

    entry = mcp_commands._build_local_mcp_json(
        ["conport"], _catalog("bridge"), repo_root=launcher_repo
    )["mcpServers"]["conport"]

    assert entry["command"] == "sh"


def test_only_render_local_entry_and_its_builders_reach_the_bridge_entry_function():
    for fn in (
        mcp_commands._ensure_fast_problems,
        mcp_commands.mcp_init_cmd.callback,
        mcp_commands.mcp_add_cmd.callback,
    ):
        assert "_render_claude_memory_bridge_entry" not in inspect.getsource(fn)


def test_every_mcp_json_reader_is_marker_or_shadowed():
    """Every runner other than Claude that may read the shared file resolves its
    own principal by a marker or by its own config entry, never as Claude."""
    for name, spec in RUNNERS.items():
        if name == "claude":
            continue
        assert spec.isolation in {"marker", "own-file"}, name
        if spec.isolation == "marker":
            assert spec.markers, name
    assert RUNNERS["claude"].isolation == "marker"
    assert RUNNERS["claude"].markers == (("CLAUDECODE", None),)


def test_claude_started_from_grok_is_refused_not_misattributed():
    """The shared entry names no principal; a session with two markers is refused."""
    env = {"CLAUDECODE": "1", "GROK_SESSION_ID": "PLANTED-SESSION-VALUE"}

    with pytest.raises(http_stdio_bridge.BridgeStartupError):
        http_stdio_bridge.resolve_principal(None, env)

    # control: Claude alone resolves to Claude
    assert http_stdio_bridge.resolve_principal(None, {"CLAUDECODE": "1"}) == "runner:claude"


def test_fleet_preview_renders_the_bridge_for_this_checkout():
    """The agent-matrix preview with `repo_root` matches the tracked `.mcp.json`."""
    catalog = _catalog()
    outputs = fleet_catalog.generate_fleet_output_files(catalog, repo_root=REPO_ROOT)
    local = json.loads(outputs["local/.mcp.json"])

    assert local == json.loads((REPO_ROOT / ".mcp.json").read_text(encoding="utf-8"))
    for name in MEMORY_SERVERS:
        assert local["mcpServers"][name]["command"] == "sh"


def test_fleet_preview_without_repo_root_stays_direct():
    catalog = _catalog()
    local = json.loads(fleet_catalog.generate_fleet_output_files(catalog)["local/.mcp.json"])

    for name in MEMORY_SERVERS:
        assert local["mcpServers"][name]["command"] != "sh"


def test_profile_projection_renders_the_bridge_for_this_checkout():
    """Both profile files carry the bridge entries when the checkout holds the launcher."""
    catalog = _catalog()
    outputs = fleet_catalog.generate_profile_output_files(
        catalog, "core-code", repo_root=REPO_ROOT
    )
    local = json.loads(outputs["profiles/core-code/.mcp.json"])["mcpServers"]
    profile = json.loads(outputs["profiles/core-code/mcpServers.json"])["mcpServers"]

    for name in MEMORY_SERVERS:
        assert local[name]["command"] == "sh"
        assert profile[name] == local[name]
    assert local["task-orchestrator"]["type"] == "stdio"
    assert local["task-orchestrator"]["command"] != "sh"

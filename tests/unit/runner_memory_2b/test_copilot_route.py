"""W06: Copilot memory route via its user file; proxy file removal (plan Task 6, rows C14, C21).

Pure renderer tests on fakes: nothing reads a real runner config, the keychain or
the network. The home-file writer belongs to W07.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict

import pytest

from dopemux.auth.runners import RUNNERS
from dopemux.mcp import fleet_catalog, runner_configs
from dopemux.mcp.runner_configs import render_copilot_user_config

REPO_ROOT = Path(__file__).resolve().parents[3]
MEMORY_SERVERS = ("conport", "dope-memory")
PLANTED = "PLANTED-SECRET-VALUE"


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


def test_copilot_entry_goes_through_the_bridge_with_its_principal(catalog):
    rendered = render_copilot_user_config(None, catalog)

    servers = rendered["mcpServers"]
    assert set(servers) == set(MEMORY_SERVERS)
    for server, entry in servers.items():
        assert entry["command"] == "sh"
        args = entry["args"]
        assert args[args.index("--server") + 1] == server
        assert args[args.index("--principal") + 1] == RUNNERS["copilot"].principal
        assert args == runner_configs.memory_bridge_entries("copilot")[server][1]


def test_copilot_render_preserves_other_servers(catalog):
    existing = {
        "theme": "keep-me",
        "mcpServers": {
            "hand-added": {"command": "tool", "args": ["--flag"], "env": {"TOKEN": PLANTED}},
            "conport": {"command": "stale", "args": []},
        },
    }
    snapshot = copy.deepcopy(existing)

    rendered = render_copilot_user_config(existing, catalog)

    assert existing == snapshot  # input not mutated
    assert rendered["theme"] == "keep-me"
    assert rendered["mcpServers"]["hand-added"] == snapshot["mcpServers"]["hand-added"]
    assert rendered["mcpServers"]["conport"]["command"] == "sh"
    assert set(rendered["mcpServers"]) == {"hand-added", *MEMORY_SERVERS}


def test_opencode_render_is_byte_identical_to_before():
    catalog = fleet_catalog.load_root_catalog(REPO_ROOT)
    text = (REPO_ROOT / "opencode.jsonc").read_text(encoding="utf-8")

    assert fleet_catalog.validate_opencode_jsonc_parity(REPO_ROOT) == []
    assert fleet_catalog.render_opencode_jsonc(text, catalog) == text


def test_copilot_output_has_no_write_capable_direct_entry():
    catalog = fleet_catalog.load_root_catalog(REPO_ROOT)

    rendered = render_copilot_user_config(None, catalog)

    for entry in rendered["mcpServers"].values():
        assert entry["command"] == "sh"
        assert "url" not in entry
        assert entry.get("type") not in {"http", "sse"}


def test_copilot_output_has_no_unexpanded_shell_templates():
    catalog = fleet_catalog.load_root_catalog(REPO_ROOT)

    dumped = json.dumps(render_copilot_user_config(None, catalog))

    assert "${" not in dumped


def test_proxy_yaml_is_gone_from_generate_outputs():
    catalog = fleet_catalog.load_root_catalog(REPO_ROOT)

    outputs = fleet_catalog.generate_fleet_output_files(catalog)

    assert not any("copilot" in key for key in outputs)
    removed = ("render_copilot_" + "proxy_config", "validate_copilot_" + "proxy_config_parity")
    assert not any(hasattr(fleet_catalog, name) for name in removed)
    assert not (REPO_ROOT / "mcp-proxy-config.copilot.yaml").exists()


def test_quarantine_check_ignores_a_stale_copilot_output_key():
    """T07: the Copilot branch is removed; the key is no longer inspected."""
    catalog = fleet_catalog.load_root_catalog(REPO_ROOT)
    outputs = {"copilot/mcp-proxy-config.copilot.yaml": "mcpServers: [unterminated"}

    assert fleet_catalog.validate_decision_required_generated_config_quarantine(catalog, outputs) == []

"""Deterministic provisioning and overlay contracts using only synthetic assets."""

import json
from pathlib import Path
from unittest.mock import Mock

import dopemux
import pytest
import yaml

from dopemux.mcp.instance_overlay import InstanceOverlayManager
from dopemux.mcp.provision import MCPProvisioner, PINNED_VERSION


@pytest.mark.parametrize("source_kind", ["package_template", "source_tree"])
def test_provision_bundled_source_requires_marker(tmp_path, monkeypatch, source_kind):
    project = tmp_path / "project"
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    provisioner = MCPProvisioner(project)
    # Existing but incomplete higher-priority assets must not mask a valid bundle.
    for candidate in (
        project / "docker" / "mcp-servers",
        project / "docker" / "mcp-servers-source",
        provisioner.vendor_dir,
        provisioner.cache_dir,
    ):
        candidate.mkdir(parents=True)

    repo = tmp_path / "bundle"
    package = repo / "src" / "dopemux"
    package.mkdir(parents=True)
    monkeypatch.setattr(dopemux, "__file__", str(package / "__init__.py"))
    package_stack = package / "docker" / "mcp-servers"
    source_stack = repo / "docker" / "mcp-servers"
    package_stack.mkdir(parents=True)
    source_stack.mkdir(parents=True)
    (source_stack / "README.md").write_text("synthetic source stack\n")
    if source_kind == "package_template":
        (package_stack / "README.md").write_text("synthetic package stack\n")

    expected = package_stack if source_kind == "package_template" else source_stack
    assert provisioner.resolve_stack_source() == expected
    assert provisioner.get_report() == {
        "source_resolved": source_kind,
        "target_path": str(project / "docker" / "mcp-servers"),
        "method": None,
        "version": PINNED_VERSION,
    }


@pytest.mark.parametrize("task_only", [False, True])
def test_overlay_materializes_allocator_ports_consistently(tmp_path, monkeypatch, task_only):
    names = ["task-orchestrator"] if task_only else ["conport", "dope-memory", "task-orchestrator"]
    catalog = {"defaults": {"per_worktree": names}}
    ports = {
        "CONPORT_HTTP_PORT": 5104,
        "CONPORT_MCP_PORT": 5105,
        "CONPORT_INFO_PORT": 6104,
        "DOPE_MEMORY_PORT": 5120,
        "TASK_ORCHESTRATOR_HTTP_PORT": 7890,
    }
    if task_only:
        ports = {"TASK_ORCHESTRATOR_HTTP_PORT": 7890}
    allocate = Mock(return_value=ports)
    monkeypatch.setattr("dopemux.mcp.port_allocator.allocate_ports_map", allocate)
    project = tmp_path / "project"
    worktree = tmp_path / "worktree"
    manager = InstanceOverlayManager(
        project, "B", catalog=catalog, worktree=worktree, persist_leases=True
    )
    result = manager.materialize()

    allocate.assert_called_once_with(
        str(worktree.resolve()),
        names,
        catalog,
        project_root=str(project),
        persist=True,
        dry_run=False,
        source="InstanceOverlayManager",
    )
    assert result["allocator_used"] is True
    assert result["env_ports"] == ports
    conport = 3104 if task_only else 5104
    memory = 3120 if task_only else 5120
    assert result["port_map"]["ConPort"] == conport
    assert result["port_map"]["Dope-Memory"] == memory
    env = dict(
        line.split("=", 1)
        for line in Path(result["env_path"]).read_text().splitlines()
        if line and not line.startswith("#")
    )
    for name, port in ports.items():
        assert env[name] == str(port)
    assert env["DOPEMUX_CONPORT_PORT"] == str(conport)
    assert env["DOPEMUX_MEMORY_PORT"] == str(memory)
    services = yaml.safe_load(Path(result["compose_path"]).read_text())["services"]
    assert services["conport"]["ports"] == [
        f"{conport}:3004", f"{conport + 1}:3005", f"{conport + 1000}:4004"
    ]
    assert services["dope-memory"]["ports"] == [f"{memory}:3020"]
    saved = json.loads((Path(result["instance_dir"]) / "PORT_MAP.json").read_text())
    assert saved == {
        "port_map": result["port_map"],
        "env_ports": ports,
        "allocator_used": True,
        "base_port": result["base_port"],
    }


def test_overlay_unavailable_allocator_keeps_numeric_instance_fallback(
    tmp_path, monkeypatch, caplog
):
    allocate = Mock(side_effect=ValueError("synthetic unavailable allocator"))
    monkeypatch.setattr("dopemux.mcp.port_allocator.allocate_ports_map", allocate)
    manager = InstanceOverlayManager(
        tmp_path, "1", catalog={"defaults": {"per_worktree": ["conport"]}}
    )

    allocate.assert_called_once()
    assert manager.base_port == 4600
    assert manager.port_map["ConPort"] == 4604
    assert manager.port_map["Dope-Memory"] == 4620
    assert manager.env_ports == {}
    assert manager._allocator_used is False
    assert "synthetic unavailable allocator" in caplog.text

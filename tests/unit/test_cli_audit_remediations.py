from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner

import dopemux.ux.wizard as wizard_module
from dopemux.cli import cli
from dopemux.commands import mcp_commands
from dopemux.routing_cli import _set_routing_mode
from dopemux.routing_config import RoutingConfigError


def test_mcp_up_uses_argv_and_validates_services(monkeypatch):
    runner = CliRunner()
    recorded = []

    monkeypatch.setattr(mcp_commands, "_compose_services", lambda *_: {"conport", "pal"})

    def fake_run(cmd, **kwargs):
        recorded.append((list(cmd), kwargs))
        if cmd[:4] == ["docker", "network", "ls", "--format"]:
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout="dopemux-network\n",
                stderr="",
            )
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(mcp_commands.subprocess, "run", fake_run)

    result = runner.invoke(mcp_commands.mcp, ["up", "--services", "conport,pal"])

    assert result.exit_code == 0, result.output
    assert recorded[0] == (
        ["docker", "network", "ls", "--format", "{{.Name}}"],
        {"capture_output": True, "text": True, "check": False},
    )
    compose_cmd, compose_kwargs = recorded[1]
    assert compose_cmd == [
        "docker",
        "compose",
        "-f",
        "compose.yml",
        "up",
        "-d",
        "--build",
        "conport",
        "pal",
    ]
    assert compose_kwargs["check"] is True
    assert "env" in compose_kwargs
    assert str(compose_kwargs["env"].get("DOPECON_BRIDGE_TOKEN") or "").strip()


def test_default_mcp_services_uses_pal_stdio_not_legacy_pal():
    assert "pal-stdio" in mcp_commands.DEFAULT_MCP_SERVICES
    assert "pal" not in mcp_commands.DEFAULT_MCP_SERVICES


def test_mcp_up_default_starts_pal_stdio_not_pal(monkeypatch):
    runner = CliRunner()
    recorded = []

    monkeypatch.setattr(
        mcp_commands,
        "_compose_services",
        lambda *_: {"conport", "pal", "pal-stdio"},
    )

    def fake_run(cmd, **kwargs):
        recorded.append((list(cmd), kwargs))
        if cmd[:3] == ["docker", "inspect", "-f"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="false\n", stderr="")
        if cmd[:4] == ["docker", "network", "ls", "--format"]:
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout="dopemux-network\n",
                stderr="",
            )
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(mcp_commands.subprocess, "run", fake_run)

    result = runner.invoke(mcp_commands.mcp, ["up"])

    assert result.exit_code == 0, result.output
    compose_cmds = [cmd for cmd, _ in recorded if cmd[:2] == ["docker", "compose"]]
    assert compose_cmds, recorded
    compose_cmd = compose_cmds[0]
    assert "pal-stdio" in compose_cmd
    assert "pal" not in [item for item in compose_cmd if item == "pal"]
    assert ["docker", "rm", "-f", "mcp-pal"] not in [cmd for cmd, _ in recorded]


def test_mcp_up_removes_leftover_mcp_pal_before_pal_stdio(monkeypatch):
    runner = CliRunner()
    recorded = []

    monkeypatch.setattr(
        mcp_commands,
        "_compose_services",
        lambda *_: {"pal-stdio"},
    )

    def fake_run(cmd, **kwargs):
        recorded.append((list(cmd), kwargs))
        if cmd[:3] == ["docker", "inspect", "-f"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="true\n", stderr="")
        if cmd[:4] == ["docker", "network", "ls", "--format"]:
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout="dopemux-network\n",
                stderr="",
            )
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(mcp_commands.subprocess, "run", fake_run)

    result = runner.invoke(mcp_commands.mcp, ["up"])

    assert result.exit_code == 0, result.output
    cmds = [cmd for cmd, _ in recorded]
    assert ["docker", "inspect", "-f", "{{.State.Running}}", "mcp-pal"] in cmds
    assert ["docker", "rm", "-f", "mcp-pal"] in cmds
    compose_cmds = [cmd for cmd in cmds if cmd[:2] == ["docker", "compose"]]
    assert compose_cmds
    assert cmds.index(["docker", "rm", "-f", "mcp-pal"]) < cmds.index(compose_cmds[0])


def test_mcp_up_does_not_compose_up_when_only_task_orchestrator_filtered(
    monkeypatch,
):
    runner = CliRunner()
    recorded = []

    monkeypatch.delenv("DOPECON_BRIDGE_TOKEN", raising=False)
    monkeypatch.setattr(
        mcp_commands, "_compose_services", lambda *_: {"task-orchestrator"}
    )
    monkeypatch.setattr(mcp_commands, "DEFAULT_MCP_SERVICES", {"task-orchestrator"})

    def fake_run(cmd, **kwargs):
        recorded.append((list(cmd), kwargs))
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(mcp_commands.subprocess, "run", fake_run)

    result = runner.invoke(mcp_commands.mcp, ["up"])

    assert result.exit_code == 0, result.output
    assert not any(cmd[:2] == ["docker", "compose"] for cmd, _ in recorded)
    assert "No compose services left to start" in result.output


def test_mcp_rejects_invalid_service_before_subprocess(monkeypatch):
    runner = CliRunner()

    monkeypatch.setattr(mcp_commands, "_compose_services", lambda *_: {"conport"})
    monkeypatch.setattr(
        mcp_commands.subprocess,
        "run",
        lambda *args, **kwargs: pytest.fail("subprocess must not run"),
    )

    result = runner.invoke(mcp_commands.mcp, ["logs", "--service", "conport;rm -rf /"])

    assert result.exit_code != 0
    assert "Unknown compose service" in result.output


def test_mcp_status_propagates_docker_failure(monkeypatch):
    runner = CliRunner()

    def fake_run(cmd, *, check):
        raise subprocess.CalledProcessError(2, cmd)

    monkeypatch.setattr(mcp_commands.subprocess, "run", fake_run)

    result = runner.invoke(mcp_commands.mcp, ["status"])

    assert result.exit_code == 1


def test_routing_mode_update_preserves_config_fields(tmp_path: Path):
    config_path = tmp_path / "routing.yaml"
    config_path.write_text(
        "mode: subscription\nports:\n  litellm: 4010\nproviders:\n  - name: openrouter\n",
        encoding="utf-8",
    )

    _set_routing_mode(config_path, "api")

    content = config_path.read_text(encoding="utf-8")
    assert "mode: api" in content
    assert "litellm: 4010" in content
    assert "name: openrouter" in content


def test_routing_mode_update_fails_closed_on_invalid_yaml(tmp_path: Path):
    config_path = tmp_path / "routing.yaml"
    original = "mode: [\n"
    config_path.write_text(original, encoding="utf-8")

    with pytest.raises(RoutingConfigError):
        _set_routing_mode(config_path, "api")

    assert config_path.read_text(encoding="utf-8") == original


def test_decisions_subcommands_are_registered():
    decisions = cli.commands["decisions"]

    assert set(decisions.commands) == {
        "energy",
        "patterns",
        "list",
        "show",
        "query",
        "review",
        "update-outcome",
    }


def test_removed_genetic_code_commands_are_not_registered():
    assert "genetic" not in cli.commands
    assert "code" not in cli.commands


def test_operator_status_aliases_are_public_and_legacy_names_hidden():
    update_group = cli.commands["update"]

    assert "status" in update_group.commands
    assert "update-status-cmd" in update_group.commands
    assert update_group.commands["update-status-cmd"].hidden is True

    runner = CliRunner()
    update_help = runner.invoke(cli, ["update", "--help"])

    assert update_help.exit_code == 0
    assert "status" in update_help.output
    assert "update-status-cmd" not in update_help.output


def test_profile_lifecycle_commands_are_real_callbacks():
    profile_group = cli.commands["profile"]

    assert profile_group.commands["copy"].callback.__name__ == "copy_profile"
    assert profile_group.commands["edit"].callback.__name__ == "edit_profile"
    assert profile_group.commands["delete"].callback.__name__ == "delete_profile"
    assert profile_group.commands["current"].callback.__name__ == "show_profile"


def test_native_hooks_register_refuses_invalid_settings_json():
    runner = CliRunner()

    with runner.isolated_filesystem():
        settings_path = Path(".claude") / "settings.json"
        settings_path.parent.mkdir()
        settings_path.write_text("{not-json", encoding="utf-8")

        result = runner.invoke(cli, ["native-hooks", "register"])

        assert result.exit_code != 0
        assert "Invalid JSON" in result.output
        assert settings_path.read_text(encoding="utf-8") == "{not-json"


def test_native_hooks_register_global_uses_running_interpreter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Bare `python3` can resolve to an interpreter without dopemux's deps
    # (e.g. no pydantic), failing every hook. --global must pin the interpreter
    # that is running dopemux, with the absolute native_hooks.py path.
    import json
    import shlex
    import sys

    monkeypatch.setenv("HOME", str(tmp_path))
    result = CliRunner().invoke(cli, ["native-hooks", "register", "--global"])

    assert result.exit_code == 0, result.output
    settings = json.loads((tmp_path / ".claude" / "settings.json").read_text())
    commands = [
        hook["command"]
        for group in settings["hooks"]["SessionStart"]
        for hook in group["hooks"]
    ]
    assert len(commands) == 1
    argv = shlex.split(commands[0])
    assert argv[0] == sys.executable
    assert not commands[0].startswith("python3 ")
    assert argv[1].endswith("/dopemux/claude/native_hooks.py")
    assert Path(argv[1]).is_file()


def test_audit_wizard_rejects_unknown_routing_policy_before_runner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _Runner:
        def __init__(self, *_args, **_kwargs) -> None:
            pytest.fail("WizardRunner must not be constructed for invalid policy")

    monkeypatch.setattr(wizard_module, "WizardRunner", _Runner)

    result = CliRunner().invoke(
        cli,
        ["audit", "wizard", "--routing-policy", "not-a-policy"],
    )

    assert result.exit_code != 0
    assert "Invalid value for '--routing-policy'" in result.output

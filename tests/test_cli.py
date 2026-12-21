"""
Tests for the CLI module.
"""

import ast
import inspect
import textwrap
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
import yaml
from click.testing import CliRunner

from dopemux.cli import cli, _invoke_switch_role_script
from dopemux.litellm_proxy import DEFAULT_LITELLM_CONFIG
import os
import subprocess


class TestCLI:
    """Test CLI commands."""

    def test_show_version(self):
        """Test version callback function."""
        runner = CliRunner()
        result = runner.invoke(cli, ["--version"])

        assert result.exit_code == 0
        assert "Dopemux" in result.output

    def test_cli_group_help(self):
        """Test CLI group help output."""
        runner = CliRunner()
        result = runner.invoke(cli, ["--help"])

        assert result.exit_code == 0
        assert "Ritual Daemon of Focused Development" in result.output
        assert "flight-deck for neurodivergent developers" in result.output
        assert "init" in result.output
        assert "start" in result.output
        assert "save" in result.output
        assert "restore" in result.output
        assert "status" in result.output
        assert "task" in result.output

    def test_cli_group_help_includes_kernel(self):
        """Kernel command group should be exposed in top-level help."""
        runner = CliRunner()
        result = runner.invoke(cli, ["--help"])

        assert result.exit_code == 0
        assert "kernel" in result.output

    def test_cli_verbose_flag(self):
        """Test verbose flag is passed to context."""
        runner = CliRunner()

        # Mock the init command to access context
        with patch("dopemux.cli.ConfigManager"):
            with patch("dopemux.cli.Path.exists", return_value=True):
                with patch("dopemux.cli.Path.resolve", return_value=Path("/test")):
                    with patch("dopemux.cli.Path.mkdir"):
                        with patch("dopemux.cli.init_project", return_value=True):
                            with patch("dopemux.cli.ClaudeConfigurator"):
                                with patch("dopemux.cli.ContextManager"):
                                    result = runner.invoke(cli, ["-v", "init", "."])

        # Should not fail with verbose flag
        assert result.exit_code == 0

    @patch("dopemux.cli.ConfigManager")
    @patch("dopemux.cli.Path.exists")
    @patch("dopemux.cli.ClaudeConfigurator")
    @patch("dopemux.cli.ContextManager")
    def test_init_command_success(
        self, mock_context, mock_configurator, mock_exists, mock_config
    ):
        """Test successful project initialization."""
        mock_exists.return_value = True

        runner = CliRunner()
        with patch("dopemux.cli.Path.resolve", return_value=Path("/test/project")):
            with patch("dopemux.cli.Path.mkdir"):
                with patch("dopemux.cli.init_project", return_value=True):
                    result = runner.invoke(cli, ["init", "."])

        assert result.exit_code == 0
        assert "Project Initialized" in result.output

    def test_init_command_nonexistent_directory(self):
        """Test init command with non-existent directory."""
        runner = CliRunner()

        with patch("dopemux.cli.Path.exists", return_value=False):
            result = runner.invoke(cli, ["init", "/nonexistent"])

        assert result.exit_code == 1
        assert "does not exist" in result.output

    @patch("dopemux.cli.ConfigManager")
    @patch("dopemux.cli.Path.exists")
    def test_init_command_already_initialized(self, mock_exists, mock_config):
        """Test init command when project is already initialized."""

        # Click may probe the path type first; the command itself then checks the
        # workspace path and the `.dopemux/` directory.
        def side_effect(*args, **kwargs):
            if not args:
                return False
            return ".dopemux" in str(args[0])

        mock_exists.side_effect = side_effect

        runner = CliRunner()
        with patch("dopemux.cli.Path.resolve", return_value=Path("/test/project")):
            result = runner.invoke(cli, ["init", "."])

        assert result.exit_code == 1
        assert "already initialized" in result.output

    @patch("dopemux.cli.ConfigManager")
    @patch("dopemux.cli.Path.exists")
    @patch("dopemux.cli.ClaudeConfigurator")
    @patch("dopemux.cli.ContextManager")
    def test_init_command_force_overwrite(
        self, mock_context, mock_configurator, mock_exists, mock_config
    ):
        """Test init command with force flag."""

        # Mock that project is already initialized
        def side_effect(*args, **kwargs):
            path_str = str(args[0]) if args else ""
            if ".dopemux" in path_str:
                return True
            if "project" in path_str:
                return True
            return False

        mock_exists.side_effect = side_effect

        runner = CliRunner()
        with patch("dopemux.cli.Path.resolve", return_value=Path("/test/project")):
            with patch("dopemux.cli.Path.mkdir"):
                with patch("dopemux.cli.init_project", return_value=True):
                    result = runner.invoke(cli, ["init", "--force", "."])

        assert result.exit_code == 0
        assert "Project Initialized" in result.output

    @patch("dopemux.cli.ConfigManager")
    @patch("dopemux.cli.Path.cwd")
    @patch("dopemux.cli.ContextManager")
    @patch("dopemux.cli.ClaudeLauncher")
    @patch("dopemux.cli.AttentionMonitor")
    def test_start_command_success(
        self, mock_attention, mock_launcher, mock_context, mock_cwd, mock_config
    ):
        """Test successful start command."""
        mock_cwd.return_value = Path("/test/project")

        # Mock that project is initialized
        mock_project_path = Mock()
        mock_project_path.__truediv__ = Mock(return_value=Mock())
        mock_project_path.__truediv__.return_value.exists.return_value = True

        mock_context_manager = Mock()
        mock_context_manager.restore_latest.return_value = {"current_goal": "Test goal"}
        mock_context.return_value = mock_context_manager

        mock_claude_launcher = Mock()
        mock_claude_launcher.launch.return_value = Mock()
        mock_launcher.return_value = mock_claude_launcher

        runner = CliRunner()
        os.environ["DOPEMUX_SKIP_SWITCH_ROLE_SCRIPT"] = "1"
        with patch("dopemux.cli.Path", return_value=mock_project_path):
            result = runner.invoke(cli, ["start"])

        assert result.exit_code == 0

    def test_start_command_role_dry_run(self, monkeypatch):
        """Dry-run with role should preview profile changes and exit early."""

        runner = CliRunner()
        os.environ["DOPEMUX_SKIP_SWITCH_ROLE_SCRIPT"] = "1"

        from dopemux import cli as dopemux_cli

        class DummyProfile:
            name = "quickfix"
            mcps = ["conport", "serena", "pal"]

        class DummyProfileManager:
            def __init__(self):
                self.profile = DummyProfile()

            def get_profile(self, name):
                return self.profile if name == "quickfix" else None

            def set_active_profile(self, workspace, profile_name):
                self.last_set = (workspace, profile_name)

        class DummyClaudeConfig:
            def __init__(self):
                self.calls = []

            def apply_profile(self, profile, create_backup=True, dry_run=False):
                self.calls.append(
                    {
                        "profile": profile.name,
                        "create_backup": create_backup,
                        "dry_run": dry_run,
                    }
                )
                return {"mcpServers": {name: {} for name in profile.mcps}}

        dummy_manager = DummyProfileManager()
        dummy_config = DummyClaudeConfig()

        monkeypatch.setattr(dopemux_cli, "ProfileManager", lambda: dummy_manager)
        monkeypatch.setattr(dopemux_cli, "ClaudeConfig", lambda *a, **k: dummy_config)

        result = runner.invoke(cli, ["start", "--role", "quickfix", "--dry-run"])

        assert result.exit_code == 0, result.output
        assert "Dry run" in result.output
        assert "quickfix" in result.output
        assert any(call["dry_run"] for call in dummy_config.calls)

    def test_start_command_profile_dry_run(self, monkeypatch):
        """Dry-run with explicit role (profile) should preview profile MCPs."""

        runner = CliRunner()
        os.environ["DOPEMUX_SKIP_SWITCH_ROLE_SCRIPT"] = "1"
        monkeypatch.delenv("DOPEMUX_AGENT_ROLE", raising=False)

        from dopemux import cli as dopemux_cli

        class _DummyServer:
            def __init__(self, enabled=True):
                self.enabled = enabled

        class DummyConfigState:
            mcp_servers = {"conport": _DummyServer(True), "zen": _DummyServer(True)}

        class DummyConfigManager:
            def load_config(self):
                return DummyConfigState()

        class DummyProfile:
            name = "developer"
            mcps = ["conport", "serena", "zen"]

        class DummyProfileManager:
            def get_profile(self, name):
                return DummyProfile() if name == "developer" else None

        class DummyClaudeConfig:
            def __init__(self):
                self.calls = []

            def apply_profile(self, profile, create_backup=True, dry_run=False):
                self.calls.append(
                    {
                        "profile": profile.name,
                        "create_backup": create_backup,
                        "dry_run": dry_run,
                    }
                )
                return {"mcpServers": {name: {} for name in profile.mcps}}

        dummy_config = DummyClaudeConfig()
        monkeypatch.setattr(dopemux_cli, "ConfigManager", lambda *a, **k: DummyConfigManager())
        monkeypatch.setattr(dopemux_cli, "ProfileManager", lambda: DummyProfileManager())
        monkeypatch.setattr(dopemux_cli, "ClaudeConfig", lambda *a, **k: dummy_config)

        # Mock role activation to return a spec that points to our profile.
        from collections import namedtuple
        RoleSpec = namedtuple("RoleSpec", ["label", "key", "description", "profile_name", "required_servers", "optional_servers", "attention_state"])
        mock_spec = RoleSpec("Developer", "developer", "Dev mode", "developer", [], [], "variable")

        class MockActivation:
            spec = mock_spec
            enabled_servers = []
            disabled_servers = []
            missing_required = []
            missing_optional = []

        monkeypatch.setattr(dopemux_cli, "activate_role", lambda *a, **k: MockActivation())

        result = runner.invoke(cli, ["start", "--role", "developer", "--dry-run"])

        assert result.exit_code == 0, result.output
        assert "Dry run" in result.output
        # Profile might not be applied if dry_run=True exits early
        # Code: if dry_run: ... if pending_profile_name: ... claude_config.apply_profile ...

        assert any(call["dry_run"] for call in dummy_config.calls)

    def test_start_command_profile_dry_run_unknown_profile(self, monkeypatch):
        """Dry-run with unknown role should exit with error."""

        runner = CliRunner()
        os.environ["DOPEMUX_SKIP_SWITCH_ROLE_SCRIPT"] = "1"
        monkeypatch.delenv("DOPEMUX_AGENT_ROLE", raising=False)

        # If we use --role with unknown role, it exits 1
        result = runner.invoke(cli, ["start", "--role", "missing-profile", "--dry-run"])

        assert result.exit_code == 1, result.output
        assert "Unknown role" in result.output

    def test_start_command_has_no_local_subprocess_import(self):
        """Regression: avoid local 'import subprocess' in start() that breaks exception handling."""
        from dopemux import cli as dopemux_cli

        start_source = inspect.getsource(dopemux_cli.start.callback)
        module_ast = ast.parse(textwrap.dedent(start_source))
        start_def = module_ast.body[0]

        local_imports = [
            node
            for node in ast.walk(start_def)
            if isinstance(node, ast.Import)
            and any(alias.name == "subprocess" for alias in node.names)
        ]

        assert local_imports == []

    def test_invoke_switch_role_script_executes(self, monkeypatch, tmp_path):
        # Code expects script at Path.home() / ".claude" / "switch-role.sh"
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()
        script = claude_dir / "switch-role.sh"
        script.write_text("#!/bin/bash\nexit 0\n")
        script.chmod(0o755)

        monkeypatch.setenv("DOPEMUX_SKIP_SWITCH_ROLE_SCRIPT", "0")
        monkeypatch.setattr(Path, "home", lambda: tmp_path)

        calls = []

        def fake_run(cmd, check):
            calls.append(cmd)
            assert check is True
            return 0

        monkeypatch.setattr(subprocess, "run", fake_run)
        _invoke_switch_role_script("act")
        assert calls, "switch-role script was not invoked"

    @patch("dopemux.cli.ConfigManager")
    def test_start_command_not_initialized(self, mock_config):
        """Test start command when project is not initialized."""
        runner = CliRunner()
        os.environ["DOPEMUX_SKIP_SWITCH_ROLE_SCRIPT"] = "1"

        with patch("dopemux.cli.Path.cwd", return_value=Path("/test")):
            with patch("dopemux.cli.Path.exists", return_value=False):
                # Don't confirm initialization
                result = runner.invoke(cli, ["start"], input="n\n")

        assert result.exit_code == 1

    @patch("dopemux.cli.ConfigManager")
    @patch("dopemux.cli.ContextManager")
    def test_save_command_success(self, mock_context, mock_config):
        """Test successful save command."""
        mock_context_manager = Mock()
        mock_context_manager.save_context.return_value = "session-123"
        mock_context.return_value = mock_context_manager

        runner = CliRunner()
        with patch("dopemux.cli.Path.cwd", return_value=Path("/test")):
            with patch("dopemux.cli.Path.exists", return_value=True):
                result = runner.invoke(cli, ["save", "--message", "Test save"])

        assert result.exit_code == 0
        assert "Context saved" in result.output

    @patch("dopemux.cli.ConfigManager")
    def test_save_command_not_initialized(self, mock_config):
        """Test save command when project is not initialized."""
        runner = CliRunner()

        with patch("dopemux.cli.Path.cwd", return_value=Path("/test")):
            with patch("dopemux.cli.Path.exists", return_value=False):
                result = runner.invoke(cli, ["save"])

        assert result.exit_code == 1
        assert "No Dopemux project found" in result.output

    @patch("dopemux.cli.ConfigManager")
    @patch("dopemux.cli.ContextManager")
    def test_restore_command_success(self, mock_context, mock_config):
        """Test successful restore command."""
        mock_context_manager = Mock()
        mock_context_manager.restore_session.return_value = {
            "timestamp": "2024-01-01T12:00:00",
            "current_goal": "Test goal",
            "open_files": ["file1.py", "file2.py"],
        }
        mock_context.return_value = mock_context_manager

        runner = CliRunner()
        with patch("dopemux.cli.Path.cwd", return_value=Path("/test")):
            with patch("dopemux.cli.Path.exists", return_value=True):
                result = runner.invoke(cli, ["restore", "--session", "session-123"])

        assert result.exit_code == 0
        assert "Restored session" in result.output

    @patch("dopemux.cli.ConfigManager")
    @patch("dopemux.cli.ContextManager")
    def test_restore_command_list_sessions(self, mock_context, mock_config):
        """Test restore command with list flag."""
        mock_context_manager = Mock()
        mock_context_manager.list_sessions.return_value = [
            {
                "id": "session-1",
                "timestamp": "2024-01-01T12:00:00",
                "current_goal": "Goal 1",
                "open_files": ["file1.py"],
            },
            {
                "id": "session-2",
                "timestamp": "2024-01-01T13:00:00",
                "current_goal": "Goal 2",
                "open_files": ["file2.py"],
            },
        ]
        mock_context.return_value = mock_context_manager

        runner = CliRunner()
        with patch("dopemux.cli.Path.cwd", return_value=Path("/test")):
            with patch("dopemux.cli.Path.exists", return_value=True):
                result = runner.invoke(cli, ["restore", "--list"])

        assert result.exit_code == 0
        assert "Available Sessions" in result.output
        assert "session-1" in result.output
        assert "session-2" in result.output

    def test_restore_command_has_single_module_definition(self):
        """Regression: restore should have one top-level definition matching the registered Click callback."""
        from dopemux import cli as dopemux_cli

        cli_source = Path(dopemux_cli.__file__).read_text(encoding="utf-8")
        module_ast = ast.parse(cli_source)
        restore_defs = [
            node
            for node in module_ast.body
            if isinstance(node, ast.FunctionDef) and node.name == "restore"
        ]

        assert len(restore_defs) == 1

        registered_restore = dopemux_cli.cli.commands["restore"]
        restore_node = restore_defs[0]
        expected_start_line = min(
            [restore_node.lineno, *(decorator.lineno for decorator in restore_node.decorator_list)]
        )
        assert inspect.unwrap(registered_restore.callback).__code__.co_firstlineno == expected_start_line

    @patch("dopemux.cli.ConfigManager")
    @patch("dopemux.cli.AttentionMonitor")
    @patch("dopemux.cli.ContextManager")
    @patch("dopemux.cli.TaskDecomposer")
    def test_status_command_all_metrics(
        self, mock_decomposer, mock_context, mock_attention, mock_config
    ):
        """Test status command showing all metrics."""
        # Mock attention monitor
        mock_attention_monitor = Mock()
        mock_attention_monitor.get_current_metrics.return_value = {
            "attention_state": "focused",
            "session_duration": 30.5,
            "focus_score": 0.8,
            "context_switches": 2,
        }
        mock_attention.return_value = mock_attention_monitor

        # Mock context manager
        mock_context_manager = Mock()
        mock_context_manager.get_current_context.return_value = {
            "current_goal": "Test goal",
            "open_files": ["file1.py"],
            "last_save": "10 minutes ago",
            "git_branch": "main",
        }
        mock_context.return_value = mock_context_manager

        # Mock task decomposer
        mock_task_decomposer = Mock()
        mock_task_decomposer.get_progress.return_value = {
            "tasks": [
                {
                    "name": "Task 1",
                    "completed": True,
                    "in_progress": False,
                    "progress": 1.0,
                },
                {
                    "name": "Task 2",
                    "completed": False,
                    "in_progress": True,
                    "progress": 0.5,
                },
            ]
        }
        mock_decomposer.return_value = mock_task_decomposer

        runner = CliRunner()
        with patch("dopemux.cli.Path.cwd", return_value=Path("/test")):
            with patch("dopemux.cli.Path.exists", return_value=True):
                result = runner.invoke(cli, ["status"])

        assert result.exit_code == 0
        assert "Attention Metrics" in result.output
        assert "INFERRED" in result.output
        assert "Context Information" in result.output
        assert "Task Progress" in result.output

    @patch("dopemux.cli.AttentionMonitor")
    def test_status_attention_no_data_fails_honest(self, mock_attention):
        """Test status --attention does not render fabricated defaults."""
        mock_attention_monitor = Mock()
        mock_attention_monitor.get_current_metrics.return_value = {
            "attention_state": "unavailable",
            "session_duration": None,
            "focus_score": None,
            "context_switches": None,
            "data_status": "unavailable",
            "status_message": "no active monitoring data",
            "monitoring_active": False,
        }
        mock_attention.return_value = mock_attention_monitor

        runner = CliRunner()
        with patch("dopemux.cli.Path.cwd", return_value=Path("/test")):
            with patch("dopemux.cli.Path.exists", return_value=True):
                result = runner.invoke(cli, ["status", "--attention"])

        assert result.exit_code == 0
        assert "UNAVAILABLE" in result.output
        assert "no active monitoring data" in result.output
        assert "INFERRED" not in result.output
        assert "50%" not in result.output
        assert "normal" not in result.output

    @patch("dopemux.cli.ConfigManager")
    @patch("dopemux.cli.TaskDecomposer")
    def test_task_command_add_task(self, mock_decomposer, mock_config):
        """Test adding a task via task command."""
        mock_task_decomposer = Mock()
        mock_task_decomposer.add_task.return_value = "task-123"
        mock_decomposer.return_value = mock_task_decomposer

        runner = CliRunner()
        with patch("dopemux.cli.Path.cwd", return_value=Path("/test")):
            with patch("dopemux.cli.Path.exists", return_value=True):
                result = runner.invoke(
                    cli,
                    [
                        "task",
                        "Implement new feature",
                        "--duration",
                        "30",
                        "--priority",
                        "high",
                    ],
                )

        assert result.exit_code == 0
        assert "Task added" in result.output
        mock_task_decomposer.add_task.assert_called_once_with(
            description="Implement new feature", duration=30, priority="high"
        )

    @patch("dopemux.cli.ConfigManager")
    @patch("dopemux.cli.TaskDecomposer")
    def test_task_command_list_tasks(self, mock_decomposer, mock_config):
        """Test listing tasks via task command."""
        mock_task_decomposer = Mock()
        mock_task_decomposer.list_tasks.return_value = [
            {
                "description": "Task 1",
                "priority": "high",
                "estimated_duration": 25,
                "status": "completed",
            },
            {
                "description": "Task 2",
                "priority": "medium",
                "estimated_duration": 15,
                "status": "in_progress",
            },
        ]
        mock_decomposer.return_value = mock_task_decomposer

        runner = CliRunner()
        with patch("dopemux.cli.Path.cwd", return_value=Path("/test")):
            with patch("dopemux.cli.Path.exists", return_value=True):
                result = runner.invoke(cli, ["task", "--list"])

        assert result.exit_code == 0
        assert "Current Tasks" in result.output
        assert "Task 1" in result.output
        assert "Task 2" in result.output

    @patch("dopemux.cli.ConfigManager")
    @patch("dopemux.cli.TaskDecomposer")
    def test_task_command_missing_description(self, mock_decomposer, mock_config):
        """Test task command with missing description."""
        mock_decomposer.return_value = Mock()

        runner = CliRunner()
        with patch("dopemux.cli.Path.cwd", return_value=Path("/test")):
            with patch("dopemux.cli.Path.exists", return_value=True):
                result = runner.invoke(cli, ["task"])

        assert result.exit_code == 1
        assert "Description required" in result.output

    # Tests related to alt-routing removed as the feature is out of scope/unrequested

    def test_attention_emoji_mapping(self):
        """Test _get_attention_emoji function."""
        from dopemux.cli import _get_attention_emoji

        assert _get_attention_emoji("focused") == "🎯"
        assert _get_attention_emoji("scattered") == "🌪️"
        assert _get_attention_emoji("hyperfocus") == "🔥"
        assert _get_attention_emoji("normal") == "😊"
        assert _get_attention_emoji("distracted") == "😵‍💫"
        assert _get_attention_emoji("unknown") == "❓"
        assert _get_attention_emoji(None) == "❓"

    @patch("dopemux.cli.console")
    def test_main_function_keyboard_interrupt(self, mock_console):
        """Test main function handling keyboard interrupt."""
        from dopemux.cli import main

        with patch("dopemux.cli.cli", side_effect=KeyboardInterrupt):
            with pytest.raises(SystemExit) as exc_info:
                main()

            assert exc_info.value.code == 1
            # Code uses console.logger.info
            mock_console.logger.info.assert_called_with(
                "\n[warning]⏸️ Interrupted by user[/warning]"
            )

    @patch("dopemux.cli.console")
    def test_main_function_general_exception(self, mock_console):
        """Test main function handling general exception."""
        from dopemux.cli import main

        with patch("dopemux.cli.cli", side_effect=Exception("Test error")):
            with pytest.raises(SystemExit) as exc_info:
                main()

            assert exc_info.value.code == 1
            # Code uses console.logger.error with rich Text object
            assert mock_console.logger.error.called
            args, _ = mock_console.logger.error.call_args
            assert "Test error" in str(args[0])

    @patch("dopemux.cli.console")
    def test_main_function_debug_mode(self, mock_console):
        """Test main function in debug mode."""
        from dopemux.cli import main

        with patch("sys.argv", ["dopemux", "--debug"]):
            with patch("dopemux.cli.cli", side_effect=Exception("Test error")):
                with pytest.raises(Exception):  # Should re-raise in debug mode
                    main()

    @patch("dopemux.cli.ConfigManager")
    @patch("dopemux.cli.ContextManager")
    def test_start_command_with_context_restore(self, mock_context, mock_config):
        """Test start command that restores context."""
        mock_context_manager = Mock()
        mock_context_manager.restore_session.return_value = {
            "timestamp": "2024-01-01T12:00:00",
            "current_goal": "Continue feature development",
        }
        mock_context.return_value = mock_context_manager

        runner = CliRunner()
        with patch("dopemux.cli.Path.cwd", return_value=Path("/test")):
            with patch("dopemux.cli.Path.exists", return_value=True):
                with patch("dopemux.cli.ClaudeLauncher") as mock_launcher:
                    with patch("dopemux.cli.AttentionMonitor"):
                        result = runner.invoke(
                            cli, ["start", "--session", "session-123"]
                        )

        assert result.exit_code == 0
        mock_context_manager.restore_session.assert_called_with("session-123")

    @patch("dopemux.cli.ConfigManager")
    @patch("dopemux.cli.ContextManager")
    def test_save_command_force_flag(self, mock_context, mock_config):
        """Test save command with force flag."""
        mock_context_manager = Mock()
        mock_context_manager.save_context.return_value = "session-456"
        mock_context.return_value = mock_context_manager

        runner = CliRunner()
        with patch("dopemux.cli.Path.cwd", return_value=Path("/test")):
            with patch("dopemux.cli.Path.exists", return_value=True):
                result = runner.invoke(cli, ["save", "--force"])

        assert result.exit_code == 0
        mock_context_manager.save_context.assert_called_with(message=None, force=True)

    def test_init_command_custom_template(self):
        """Test init command with custom template."""
        runner = CliRunner()

        with patch("dopemux.cli.ConfigManager"):
            with patch("dopemux.cli.Path.exists", return_value=True):
                with patch("dopemux.cli.Path.resolve", return_value=Path("/test")):
                    with patch("dopemux.cli.Path.mkdir"):
                        with patch("dopemux.cli.init_project", return_value=True):
                            with patch("dopemux.cli.ClaudeConfigurator") as mock_configurator:
                                with patch("dopemux.cli.ContextManager"):
                                    result = runner.invoke(
                                        cli, ["init", "--template", "rust", "."]
                                    )

        assert result.exit_code == 0
        # Verify template was passed to configurator
        mock_configurator.return_value.setup_project_config.assert_called_once()
        call_args = mock_configurator.return_value.setup_project_config.call_args
        assert call_args[0][1] == "rust"  # template argument

    @staticmethod
    def _init_with_installed_template(tmp_path, args, existing_doctrine=None):
        """Run `dopemux init` on a real directory; init_project installs a template CLAUDE.md.

        Returns the call to setup_project_config, whose ``force`` decides whether the
        generated doctrine may replace the file.
        """
        if existing_doctrine is not None:
            (tmp_path / ".claude").mkdir()
            (tmp_path / ".claude" / "CLAUDE.md").write_text(existing_doctrine)

        def fake_init_project(workspace, profile, force):
            # Like ProjectInitializer.install_templates(): keep an existing file,
            # otherwise install the shipped template.
            (workspace / ".claude").mkdir(exist_ok=True)
            target = workspace / ".claude" / "CLAUDE.md"
            if not target.exists():
                target.write_text("# shipped init template\n")
            return True

        runner = CliRunner()
        with patch("dopemux.cli.ConfigManager"), patch("dopemux.cli.ContextManager"), patch(
            "dopemux.cli.init_project", side_effect=fake_init_project
        ), patch("dopemux.cli.ClaudeConfigurator") as mock_configurator:
            result = runner.invoke(cli, ["init", *args, str(tmp_path)])

        assert result.exit_code == 0, result.output
        return mock_configurator.return_value.setup_project_config.call_args

    def test_init_fresh_project_lets_generation_replace_installed_template(self, tmp_path):
        """No doctrine before init: the template installed by this run may be replaced."""
        call = self._init_with_installed_template(tmp_path, [])
        assert call.kwargs["force"] is True

    def test_init_keeps_doctrine_that_existed_before_init(self, tmp_path):
        """A CLAUDE.md that existed before init is the user's and is kept."""
        call = self._init_with_installed_template(tmp_path, [], existing_doctrine="# mine\n")
        assert call.kwargs["force"] is False

    def test_init_force_regenerates_existing_doctrine(self, tmp_path):
        """--force regenerates even a CLAUDE.md that existed before init."""
        call = self._init_with_installed_template(
            tmp_path, ["--force"], existing_doctrine="# mine\n"
        )
        assert call.kwargs["force"] is True

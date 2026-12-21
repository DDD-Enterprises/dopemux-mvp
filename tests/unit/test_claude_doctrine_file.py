"""The doctrine file is CLAUDE.md: how dopemux finds it, keeps it and creates it.

Claude Code loads ``CLAUDE.md``. On a case-sensitive filesystem (Linux, CI) a file
named ``claude.md`` is a different file that is never loaded; on a case-insensitive
one (macOS) the two names are one file. These tests sit in ``tests/unit`` so that the
Linux unit job in CI runs them, and the tests that depend on the filesystem assert
the right answer for whichever filesystem they run on.
"""

from pathlib import Path
from unittest.mock import patch

from click.testing import CliRunner

from dopemux.claude.configurator import ClaudeConfigurator, resolve_doctrine_file
from dopemux.cli import cli


class TestResolveDoctrineFile:
    """``resolve_doctrine_file`` picks CLAUDE.md, a legacy claude.md, or CLAUDE.md.

    macOS is case-insensitive, so the legacy case patches the existence checks
    to be meaningful on every filesystem; the on-disk-name assertions use the
    exact directory listing, which keeps the case the file was created with.
    """

    @staticmethod
    def _on_disk(claude_dir):
        return {p.name for p in claude_dir.iterdir()}

    def test_prefers_claude_md_when_present(self, tmp_path):
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()
        (claude_dir / "CLAUDE.md").write_text("# Doctrine\n")

        resolved = resolve_doctrine_file(claude_dir)

        assert resolved.name == "CLAUDE.md"
        assert resolved.read_text() == "# Doctrine\n"

    def test_prefers_claude_md_when_both_exist(self, tmp_path):
        claude_dir = tmp_path / ".claude"

        with patch.object(Path, "exists", autospec=True, return_value=True):
            resolved = resolve_doctrine_file(claude_dir)

        assert resolved.name == "CLAUDE.md"

    def test_falls_back_to_legacy_lowercase_file(self, tmp_path):
        claude_dir = tmp_path / ".claude"

        with patch.object(
            Path, "exists", autospec=True, side_effect=lambda p: p.name == "claude.md"
        ):
            resolved = resolve_doctrine_file(claude_dir)

        assert resolved.name == "claude.md"

    def test_legacy_file_on_this_filesystem(self, tmp_path):
        """A lone claude.md is the legacy file on a case-sensitive filesystem, and
        the same file as CLAUDE.md on a case-insensitive one."""
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()
        (claude_dir / "claude.md").write_text("# legacy\n")
        case_insensitive = (claude_dir / "CLAUDE.md").exists()

        resolved = resolve_doctrine_file(claude_dir)

        assert resolved.name == ("CLAUDE.md" if case_insensitive else "claude.md")
        assert resolved.read_text() == "# legacy\n"

    def test_defaults_to_claude_md_when_neither_exists(self, tmp_path):
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()

        resolved = resolve_doctrine_file(claude_dir)

        assert resolved.name == "CLAUDE.md"
        assert not resolved.exists()

    def test_create_writes_claude_md_when_neither_exists(self, config_manager, tmp_path):
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()

        ClaudeConfigurator(config_manager)._create_claude_md(claude_dir, "python")

        assert self._on_disk(claude_dir) == {"CLAUDE.md"}

    def test_persona_reference_updates_legacy_file_in_place(self, config_manager, tmp_path):
        """A user's legacy claude.md is edited in place, never renamed or duplicated."""
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()
        (claude_dir / "claude.md").write_text("# Doctrine\n\nbody\n")

        ClaudeConfigurator(config_manager)._reference_persona_in_claude_md(
            claude_dir, "developer"
        )

        assert self._on_disk(claude_dir) == {"claude.md"}
        content = (claude_dir / "claude.md").read_text()
        assert "# Doctrine" in content
        assert ClaudeConfigurator.PERSONA_BLOCK_START in content


class TestSetupKeepsExistingDoctrine:
    """``dopemux init`` (setup without a role) keeps an existing doctrine file unless forced.

    With the doctrine file resolved to CLAUDE.md, the generic generator would otherwise
    overwrite a hand-authored CLAUDE.md on a case-sensitive filesystem, where it used to
    write a separate lowercase file (and macOS already lost it, since the two names are
    one file there). ``force`` is the documented way to regenerate it.
    """

    SENTINEL = "# Hand-authored doctrine\n\nKeep me.\n"

    def test_existing_claude_md_kept_without_force(self, config_manager, temp_project_dir):
        claude_dir = temp_project_dir / ".claude"
        claude_dir.mkdir()
        (claude_dir / "CLAUDE.md").write_text(self.SENTINEL)

        ClaudeConfigurator(config_manager).setup_project_config(temp_project_dir, template="python")

        assert (claude_dir / "CLAUDE.md").read_text() == self.SENTINEL

    def test_existing_legacy_claude_md_kept_without_force(self, config_manager, temp_project_dir):
        claude_dir = temp_project_dir / ".claude"
        claude_dir.mkdir()
        (claude_dir / "claude.md").write_text(self.SENTINEL)

        ClaudeConfigurator(config_manager).setup_project_config(temp_project_dir, template="python")

        assert (claude_dir / "claude.md").read_text() == self.SENTINEL

    def test_force_regenerates_existing_doctrine(self, config_manager, temp_project_dir):
        claude_dir = temp_project_dir / ".claude"
        claude_dir.mkdir()
        (claude_dir / "CLAUDE.md").write_text(self.SENTINEL)

        ClaudeConfigurator(config_manager).setup_project_config(
            temp_project_dir, template="python", force=True
        )

        content = (claude_dir / "CLAUDE.md").read_text()
        assert content != self.SENTINEL
        assert "python project" in content


class TestInitDoctrineSnapshot:
    """``dopemux init`` decides from the state before the run whether to regenerate.

    A CLAUDE.md that existed before the run is the user's and is kept unless --force.
    The template that init_project() installs during the run may be replaced.
    """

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

    def test_fresh_project_lets_generation_replace_installed_template(self, tmp_path):
        """No CLAUDE.md before init: the template installed by this run may be replaced."""
        call = self._init_with_installed_template(tmp_path, [])
        assert call.kwargs["force"] is True

    def test_keeps_claude_md_that_existed_before_init(self, tmp_path):
        """A CLAUDE.md that existed before init is the user's and is kept."""
        call = self._init_with_installed_template(tmp_path, [], existing_doctrine="# mine\n")
        assert call.kwargs["force"] is False

    def test_legacy_lowercase_file_does_not_count_as_claude_md(self, tmp_path):
        """Only a CLAUDE.md that existed before init blocks generation.

        On a case-insensitive filesystem (macOS) claude.md and CLAUDE.md are one file,
        so the doctrine existed. On a case-sensitive one (Linux) the legacy file is a
        different file that Claude Code never loads, so the generated instructions may
        replace the template installed in this run. The legacy file is never touched.
        """
        (tmp_path / ".claude").mkdir()
        (tmp_path / ".claude" / "claude.md").write_text("# legacy\n")
        case_insensitive = (tmp_path / ".claude" / "CLAUDE.md").exists()

        call = self._init_with_installed_template(tmp_path, [])

        assert call.kwargs["force"] is (not case_insensitive)
        assert (tmp_path / ".claude" / "claude.md").read_text() == "# legacy\n"

    def test_force_regenerates_existing_doctrine(self, tmp_path):
        """--force regenerates even a CLAUDE.md that existed before init."""
        call = self._init_with_installed_template(
            tmp_path, ["--force"], existing_doctrine="# mine\n"
        )
        assert call.kwargs["force"] is True

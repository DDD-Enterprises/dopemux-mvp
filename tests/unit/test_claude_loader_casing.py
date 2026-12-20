"""Casing and compatibility contracts for project-level Claude loaders."""

import subprocess
import tomllib
from pathlib import Path

import pytest

from dopemux.claude.configurator import ClaudeConfigurator
from dopemux.project_init import ProjectInitializer


ROOT = Path(__file__).resolve().parents[2]
TRACKED_LOADERS = {
    ".claude/CLAUDE.md",
    "config/.claude/CLAUDE.md",
    "docker/.claude/CLAUDE.md",
    "scripts/.claude/CLAUDE.md",
    "services/.claude/CLAUDE.md",
    "shared/.claude/CLAUDE.md",
    "src/.claude/CLAUDE.md",
    "tests/.claude/CLAUDE.md",
    "tools/.claude/CLAUDE.md",
    "src/dopemux/templates/init/.claude/CLAUDE.md",
    "tests/resources/test_docs/CLAUDE.md",
}


def loader_names(directory):
    return {entry.name for entry in directory.iterdir() if entry.name.lower() == "claude.md"}


def test_exact_tracked_paths():
    tracked_paths = {
        name.decode("utf-8")
        for name in subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).split(b"\0")
    }
    folded = {name.lower() for name in TRACKED_LOADERS}
    assert {name for name in tracked_paths if name.lower() in folded} == TRACKED_LOADERS


def test_package_data_and_active_references_match_casing():
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    package_data = config["tool"]["setuptools"]["package-data"]
    assert "init/.claude/CLAUDE.md" in package_data["dopemux.templates"]
    assert "init/.claude/claude.md" not in package_data["dopemux.templates"]

    paths = (
        "AGENTS.md",
        ".claude/PROJECT_INSTRUCTIONS.md",
        ".claude/docs/MCP_DesktopCommander.md",
        "scripts/validate_adhd_doctrine_docs.py",
        "scripts/doc_mine.py",
    )
    for path in paths:
        text = (ROOT / path).read_text(encoding="utf-8")
        assert ".claude/CLAUDE.md" in text, path
        assert ".claude/claude.md" not in text, path
    copies = [
        (ROOT / base / "skills/pr-docgen-sync/scripts/pr_docgen_sync_workflow.py").read_bytes()
        for base in (".claude", ".github", "templates")
    ]
    assert copies[0] == copies[1] == copies[2]
    for prefix in (b"docker", b"services"):
        assert prefix + b"/.claude/CLAUDE.md" in copies[0]
        assert prefix + b"/.claude/claude.md" not in copies[0]


@pytest.fixture
def initializer(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    instance = ProjectInitializer(tmp_path / "project")
    monkeypatch.setattr(instance.profile_manager, "get_profile", lambda name: object())
    return instance


@pytest.mark.parametrize("name", ["CLAUDE.md", "claude.md"])
def test_full_init_and_configurator_keep_existing_loader(initializer, config_manager, name):
    project = initializer.workspace
    directory = project / ".claude"
    directory.mkdir(parents=True)
    loader = directory / name
    doctrine = b"# User doctrine\r\n\r\nKeep these trailing spaces.  "
    loader.write_bytes(doctrine)

    assert initializer.initialize("fixture")
    assert initializer.initialize("fixture", force=True)
    configurator = ClaudeConfigurator(config_manager)
    configurator.setup_project_config(project, force=True)
    assert configurator.get_project_status(project)["config_files"]["claude.md"] is True
    assert loader_names(directory) == {name}
    assert loader.read_bytes() == doctrine


def test_fresh_init_installs_canonical_template(initializer):
    project = initializer.workspace
    assert initializer.initialize("fixture")
    directory = project / ".claude"
    assert loader_names(directory) == {"CLAUDE.md"}
    expected = ROOT / "src/dopemux/templates/init/.claude/CLAUDE.md"
    assert (directory / "CLAUDE.md").read_bytes() == expected.read_bytes()
    assert initializer.initialize("fixture", force=True)
    assert loader_names(directory) == {"CLAUDE.md"}


@pytest.mark.parametrize("name", ["CLAUDE.md", "claude.md"])
def test_role_replacement_and_cleanup_preserve_unmanaged_bytes(config_manager, tmp_path, name):
    directory = tmp_path / ".claude"
    directory.mkdir()
    loader = directory / name
    cfg = ClaudeConfigurator(config_manager)
    prefix = b"# My doctrine\r\n\r\nKeep spaces here.  \r\n"
    suffix = b"\r\nKeep the final line and missing newline.  "
    prior_block = (
        cfg.PERSONA_BLOCK_START.encode()
        + b"\r\nold role\r\n"
        + cfg.PERSONA_BLOCK_END.encode()
    )
    loader.write_bytes(prefix + prior_block + suffix)
    assert cfg.setup_project_config(tmp_path, role="developer") is True
    active = directory / "active-persona.md"
    first, persona = loader.read_bytes(), active.read_bytes()
    assert first.startswith(prefix)
    assert first.endswith(suffix)
    assert first.count(b"@active-persona.md") == 1
    assert cfg.setup_project_config(tmp_path, role="developer") is True
    assert (loader.read_bytes(), active.read_bytes()) == (first, persona)

    assert cfg.setup_project_config(tmp_path, role="no-such-role") is False
    assert loader.read_bytes() == prefix + suffix
    assert loader_names(directory) == {name}
    assert not active.exists()


def test_role_activation_creates_one_canonical_loader(config_manager, tmp_path):
    cfg = ClaudeConfigurator(config_manager)
    directory = tmp_path / ".claude"
    assert cfg.setup_project_config(tmp_path, role="no-such-role") is False
    assert not loader_names(directory)
    assert cfg.setup_project_config(tmp_path, role="developer") is True
    assert loader_names(directory) == {"CLAUDE.md"}
    assert b"@active-persona.md" in (directory / "CLAUDE.md").read_bytes()


def test_distinct_loaders_refuse_before_writes(initializer, config_manager):
    project = initializer.workspace
    directory = project / ".claude"
    directory.mkdir(parents=True)
    (directory / "CLAUDE.md").write_bytes(b"same doctrine")
    try:
        with (directory / "claude.md").open("xb") as legacy:
            legacy.write(b"same doctrine")
    except FileExistsError:
        pytest.skip("Distinct case-only names require a case-sensitive filesystem")
    (directory / "active-persona.md").write_bytes(b"prior persona")
    before = {file.name: file.read_bytes() for file in directory.iterdir()}
    cfg = ClaudeConfigurator(config_manager)
    for operation in (
        initializer.install_templates,
        lambda: initializer.initialize("fixture"),
        lambda: cfg.setup_project_config(project),
        lambda: cfg.setup_project_config(project, role="developer"),
        lambda: cfg.setup_project_config(project, role="no-such-role"),
    ):
        with pytest.raises(ValueError, match="Competing Claude loaders"):
            operation()
        assert {file.name: file.read_bytes() for file in directory.iterdir()} == before
        assert {file.name for file in project.iterdir()} == {".claude"}


@pytest.mark.parametrize("name", ["CLAUDE.md", "claude.md"])
def test_loader_symlink_is_rejected_without_side_effects(initializer, config_manager, name):
    project = initializer.workspace
    directory = project / ".claude"
    directory.mkdir(parents=True)
    target = project / "untouched.md"
    target.write_bytes(b"user doctrine")
    link = directory / name
    link.symlink_to(target)
    cfg = ClaudeConfigurator(config_manager)
    for operation in (
        initializer.install_templates,
        lambda: initializer.initialize("fixture"),
        lambda: cfg.setup_project_config(project),
        lambda: cfg.setup_project_config(project, role="developer"),
        lambda: cfg.setup_project_config(project, role="no-such-role"),
    ):
        with pytest.raises(ValueError, match="not a regular file"):
            operation()
        assert target.read_bytes() == b"user doctrine"
        assert link.is_symlink()
        assert {file.name for file in directory.iterdir()} == {name}
        assert not (project / ".dopemux").exists()

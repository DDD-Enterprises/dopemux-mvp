#!/usr/bin/env python3
"""
Project Initialization for Dopemux

Implements 'dopemux init' wizard that:
1. Auto-detects project type from markers
2. Suggests appropriate profile
3. Creates .dopemux/ directory structure
4. Sets active profile
5. Creates database directories
6. Installs template files
"""

import os

import logging

logger = logging.getLogger(__name__)

import shutil
import tempfile
from pathlib import Path
from typing import Optional, List
import click
from dopemux.ui.prompts import dopemux_prompt, dopemux_confirm
from rich.panel import Panel

from .claude_loader_path import CLAUDE_LOADER_NAME, find_claude_loader
from .console import console
from .profile_manager import ProfileManager, DopemuxProfile



class ProjectInitializer:
    """Handles project initialization wizard."""

    def __init__(self, workspace: Path):
        self.workspace = Path(os.path.abspath(str(workspace)))
        self.dopemux_dir = self.workspace / ".dopemux"
        self.profile_manager = ProfileManager()

    def detect_project_type(self) -> Optional[str]:
        """
        Auto-detect project type from file markers.

        Returns:
            Suggested profile name or None
        """
        # Python ML/Data Science markers
        if any([
            (self.workspace / "requirements.txt").is_file(),
            (self.workspace / "pyproject.toml").is_file(),
            any(self.workspace.glob("*.ipynb")),
            (self.workspace / "notebooks").is_dir(),
        ]):
            # Check for ML/DS specific files
            if any([
                (self.workspace / "models").is_dir(),
                (self.workspace / "data").is_dir(),
                any(self.workspace.glob("**/train.py")),
            ]):
                return "python-ml"

        # Web development markers
        if any([
            (self.workspace / "package.json").is_file(),
            (self.workspace / "tsconfig.json").is_file(),
            (self.workspace / "next.config.js").is_file(),
            (self.workspace / "vite.config.ts").is_file(),
        ]):
            return "web-dev"

        # Rust
        if (self.workspace / "Cargo.toml").is_file():
            return "adhd-default"  # No rust-specific profile yet

        # Go
        if (self.workspace / "go.mod").is_file():
            return "adhd-default"

        # Generic Python
        if (self.workspace / "setup.py").is_file() or (self.workspace / "pyproject.toml").is_file():
            return "adhd-default"

        return None

    def initialize(self, profile_name: Optional[str] = None, force: bool = False) -> bool:
        """
        Run initialization wizard.

        Args:
            profile_name: Profile to use (prompts if None)
            force: Overwrite existing .dopemux/ directory

        Returns:
            True if successful
        """
        console.print(Panel.fit(
            "[mint]🚀 Dopemux Project Initialization[/mint]\n"
            f"Workspace: [text.dim]{self.workspace}[/text.dim]",
            border_style="info"
        ))

        # Ensure workspace directory exists (tests may provide new paths)
        try:
            self.workspace.mkdir(parents=True, exist_ok=True)
        except PermissionError:
            fallback = Path(tempfile.mkdtemp(prefix="dopemux-init-"))
            if fallback != self.workspace:
                console.print(
                    f"[warning]⚠️ Unable to create workspace at {self.workspace}; "
                    f"using {fallback} instead.[/warning]"
                )
                self.workspace = fallback
                self.dopemux_dir = self.workspace / ".dopemux"
                self.dopemux_dir.parent.mkdir(parents=True, exist_ok=True)
            else:
                raise

        # Check if already initialized
        if self.dopemux_dir.is_dir() and not force:
            console.logger.info(f"\n[warning]⚠️  Project already initialized (.dopemux/ exists)[/warning]")

            if not dopemux_confirm("Reinitialize?", default=False):
                console.logger.info("[text.dim]Cancelled. Use --force to skip confirmation.[/text.dim]")
                return False

        profiles = self.profile_manager.list_profiles()
        interactive = self._is_interactive()

        # Step 1: Profile selection
        if not profile_name:
            detected = self.detect_project_type()

            if detected:
                console.logger.info(f"\n🔍 [bold]Detected project type:[/bold] {detected}")

                if interactive:
                    if dopemux_confirm(f"Use profile '{detected}'?", default=True):
                        profile_name = detected
                    else:
                        profile_name = self._prompt_profile_selection(profiles)
                else:
                    profile_name = detected
            else:
                console.logger.info("\n[text.dim]Could not auto-detect project type[/text.dim]")
                if interactive:
                    profile_name = self._prompt_profile_selection(profiles)
                else:
                    if profiles:
                        profile_name = profiles[0].name
                        console.print(
                            f"[text.dim]Non-interactive mode detected; defaulting to profile '{profile_name}'.[/text.dim]"
                        )
                    else:
                        profile_name = "adhd-default"

        # Verify profile exists
        profile = self.profile_manager.get_profile(profile_name)
        if not profile:
            console.logger.info(f"\n[error]❌ Profile not found: {profile_name}[/error]")
            console.logger.info("[text.dim]Run: dopemux profile list[/text.dim]")
            return False


        loader = find_claude_loader(self.workspace / ".claude")

        # Step 2: Create .dopemux/ structure
        console.logger.info(f"\n📁 Creating .dopemux/ directory...")
        self.dopemux_dir.mkdir(exist_ok=True)
        (self.dopemux_dir / "databases").mkdir(exist_ok=True)

        # Step 3: Set active profile
        self.profile_manager.set_active_profile(self.workspace, profile_name)
        console.logger.info(f"   Active profile: {profile_name}")

        # Step 4: Create config.yaml (optional project overrides)
        config_file = self.dopemux_dir / "config.yaml"
        if not Path.exists(config_file):
            config_file.write_text("# Project-specific configuration overrides\n# Merged with profile settings\n")
            console.logger.info(f"   Created: .dopemux/config.yaml")

        # Step 5: Install templates
        self._install_templates(loader)

        # Step 6: Summary
        console.logger.info(f"\n✅ [success]Initialization complete![/success]")
        console.logger.info(f"\n[bold]Next steps:[/bold]")
        console.logger.info(f"  1. Review profile: [info]dopemux profile show[/info]")
        console.logger.info(f"  2. Start dopemux: [info]dopemux start[/info]")
        console.logger.info(f"  3. (Optional) Edit: [text.dim].dopemux/config.yaml[/text.dim]")

        return True

    def install_templates(self) -> None:
        """
        Install virgin template files from src/dopemux/templates/init/.

        Recursively copies template directory structure to workspace, preserving
        directory hierarchy. Skips files that already exist.
        """
        self._install_templates(find_claude_loader(self.workspace / ".claude"))

    def _install_templates(self, loader: Path | None) -> None:
        console.logger.info(f"\n📝 Installing templates...")

        # Locate templates directory relative to this file
        templates_root = Path(__file__).parent / "templates" / "init"

        if not templates_root.exists():
            console.logger.info("[warning]   Warning: Template directory not found, skipping templates[/warning]")
            return

        # Recursively copy all template files
        template_count = 0
        for template_path in templates_root.rglob("*"):
            if not template_path.is_file():
                continue

            # Calculate relative path from templates_root
            rel_path = template_path.relative_to(templates_root)
            dest_path = self.workspace / rel_path

            is_loader = rel_path == Path(".claude", CLAUDE_LOADER_NAME)
            if (is_loader and loader is not None) or (not is_loader and dest_path.exists()):
                continue

            # Create parent directories if needed
            dest_path.parent.mkdir(parents=True, exist_ok=True)

            # Copy the template file
            try:
                if is_loader:
                    content = template_path.read_bytes()
                    with dest_path.open("xb") as stream:
                        stream.write(content)
                else:
                    shutil.copy2(template_path, dest_path)
                template_count += 1
                console.logger.info(f"   Created: {rel_path}")
            except (OSError, IOError) as e:
                if is_loader:
                    raise
                logger.warning(f"Failed to copy template {rel_path}: {e}")

        if template_count > 0:
            console.logger.info(f"   Installed {template_count} template files")


    def _prompt_profile_selection(self, profiles: Optional[List[DopemuxProfile]] = None) -> str:
        """Prompt user to select a profile."""
        profiles = profiles or self.profile_manager.list_profiles()

        if not profiles:
            console.logger.info("[warning]No profiles available. Using 'adhd-default'[/warning]")
            return "adhd-default"

        console.logger.info("\n[bold]Available profiles:[/bold]")
        for i, p in enumerate(profiles, 1):
            console.logger.info(f"  {i}. [info]{p.name}[/info] - {p.description}")

        choice = dopemux_prompt(
            "\nSelect profile",
            choices=[str(i) for i in range(1, len(profiles) + 1)],
            default="1"
        )

        return profiles[int(choice) - 1].name

    @staticmethod
    def _is_interactive() -> bool:
        """Determine if stdin is interactive (TTY)."""
        try:
            stream = click.get_text_stream("stdin")
            return bool(stream and stream.isatty())
        except Exception as e:
            return False
def init_project(workspace: Path, profile: Optional[str], force: bool) -> bool:
    """Run project initialization (called from CLI)."""
    initializer = ProjectInitializer(workspace)
    return initializer.initialize(profile, force)

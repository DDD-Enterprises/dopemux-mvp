"""Amendment 39: the review finding on 708d7e809.

When the Grok memory gate fails, `generate --agent-matrix --apply` writes a preview to the
output dir. The preview must hold only what dopemux would write (the managed region), never
the user's other `.grok/config.toml` tables, which can carry credentials.

Every repo and output dir is a pytest tmp_path. Planted values are fake.
"""

from __future__ import annotations

import copy
import tomllib
from pathlib import Path
from typing import Any, Dict

import pytest

from dopemux.commands import mcp_commands
from dopemux.mcp import fleet_catalog, runner_configs

REPO_ROOT = Path(__file__).resolve().parents[3]
LAUNCHER_REL = Path("scripts") / "runner" / "dopemux-run.sh"
PLANTED = "PLANTED-SECRET-VALUE"


@pytest.fixture()
def catalog() -> Dict[str, Any]:
    return copy.deepcopy(fleet_catalog.load_root_catalog(REPO_ROOT))


@pytest.fixture()
def blocked_repo(tmp_path, monkeypatch) -> Path:
    """A repo with its own launcher and a hand-written .grok/config.toml; the Grok gate fails."""
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    (repo / LAUNCHER_REL).parent.mkdir(parents=True)
    (repo / LAUNCHER_REL).write_text("#!/bin/sh\n", encoding="utf-8")
    grok = repo / ".grok" / "config.toml"
    grok.parent.mkdir()
    grok.write_text(
        f'theme = "keep-me"\n\n[mcp_servers.private-tool]\ncommand = "tool"\n'
        f'args = ["--token={PLANTED}"]\nenv = {{ API_KEY = "{PLANTED}" }}\n',
        encoding="utf-8",
    )
    grok.chmod(0o600)
    blocked = mcp_commands.RunnerMemoryGate(
        (mcp_commands.GateCheck("fake", False, "gate check: blocked"),)
    )
    monkeypatch.setattr(mcp_commands, "evaluate_runner_memory_gate", lambda repo_path, runner: blocked)
    monkeypatch.setattr(mcp_commands, "get_repo_root", lambda fallback_cwd=False, **_kw: str(repo))
    monkeypatch.setenv("DOPEMUX_MVP_ROOT", str(repo))
    monkeypatch.delenv("DOPEMUX_PRODUCT_ROOT", raising=False)
    return repo


def _preview(blocked_repo: Path, catalog: Dict[str, Any], out: Path) -> Path:
    before = (blocked_repo / ".grok" / "config.toml").read_bytes()
    mcp_commands._apply_in_repo_agent_configs(catalog, out, ("grok",))
    assert (blocked_repo / ".grok" / "config.toml").read_bytes() == before  # refused: untouched
    return out / "grok" / "config.toml"


def test_the_preview_does_not_copy_the_users_other_tables(blocked_repo, catalog, tmp_path):
    text = _preview(blocked_repo, catalog, tmp_path / "out").read_text(encoding="utf-8")
    assert PLANTED not in text
    assert "private-tool" not in text
    assert "keep-me" not in text


def test_the_preview_shows_the_managed_memory_region(blocked_repo, catalog, tmp_path):
    preview = _preview(blocked_repo, catalog, tmp_path / "out")
    text = preview.read_text(encoding="utf-8")
    assert runner_configs.GROK_MANAGED_BEGIN in text and runner_configs.GROK_MANAGED_END in text
    assert set(tomllib.loads(text)["mcp_servers"]) == {"conport", "dope-memory"}

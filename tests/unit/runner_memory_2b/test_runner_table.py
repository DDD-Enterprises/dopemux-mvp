"""W03: the runner table, the principal list, the catalog agent matrix and .gitignore.

Marker names are the exact variable names W0 observed (plan row C19), never
prefixes: this operator's shell exports `CLAUDE_CMD` and `CLAUDE_CODE_OAUTH_TOKEN`
to every runner. No test here reads the keychain, a home directory or a real
runner config; the only subprocess is `git check-ignore` in a temp directory
with the global and system git config switched off.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict

import pytest
import yaml

from dopemux.auth import tokens
from dopemux.auth.runners import RUNNERS, RunnerSpec, markers_present

REPO_ROOT = Path(__file__).resolve().parents[3]

EXPECTED_RUNNERS = ("claude", "codex", "grok", "commandcode", "copilot")
# Plan row C19 / packet T01: exact names, codex has none.
EXPECTED_MARKERS = {
    "claude": "CLAUDECODE",
    "grok": "GROK_SESSION_ID",
    "commandcode": "COMMANDCODE_SCRATCHPAD",
    "copilot": "COPILOT_AGENT_SESSION_ID",
}
MEMORY_SERVERS = ("conport", "dope-memory")


def _catalog() -> Dict[str, Any]:
    with open(REPO_ROOT / "mcp_catalog.yaml", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def _matrices() -> Dict[str, Dict[str, str]]:
    servers = _catalog()["servers"]
    return {
        name: spec["agents"]
        for name, spec in servers.items()
        if isinstance(spec.get("agents"), dict)
    }


# --------------------------------------------------------------------------
# the table
# --------------------------------------------------------------------------


def test_runners_hold_exactly_the_five_in_scope_runners():
    assert tuple(RUNNERS) == EXPECTED_RUNNERS
    assert all(isinstance(spec, RunnerSpec) for spec in RUNNERS.values())
    assert all(RUNNERS[name].name == name for name in RUNNERS)


def test_every_runner_principal_fits_the_principal_pattern():
    for spec in RUNNERS.values():
        assert spec.principal == f"runner:{spec.name}"
        assert tokens.PRINCIPAL_RE.match(spec.principal)
        assert tokens.validate_principal(spec.principal) == spec.principal


def test_known_principals_include_all_runners():
    for spec in RUNNERS.values():
        assert tokens.is_known_principal(spec.principal), spec.principal
    for added in ("runner:grok", "runner:commandcode", "runner:copilot"):
        assert added in tokens.KNOWN_PRINCIPALS


def test_known_principals_gain_no_agy_or_opencode():
    assert "runner:agy" not in tokens.KNOWN_PRINCIPALS
    assert "runner:opencode" not in tokens.KNOWN_PRINCIPALS
    assert len(tokens.KNOWN_PRINCIPALS) == len(set(tokens.KNOWN_PRINCIPALS))


def test_marker_names_are_the_w0_names():
    for name, marker in EXPECTED_MARKERS.items():
        spec = RUNNERS[name]
        assert spec.isolation == "marker"
        assert spec.markers == ((marker, None),)


def test_markers_present_returns_every_match():
    env = {RUNNERS["claude"].markers[0][0]: "1", RUNNERS["grok"].markers[0][0]: "1"}
    assert {s.name for s in markers_present(env)} == {"claude", "grok"}


def test_markers_present_is_empty_for_an_empty_environment():
    assert markers_present({}) == ()


def test_markers_are_exact_names_not_prefixes():
    assert markers_present({"CLAUDE_CMD": "x", "CLAUDE_CODE_OAUTH_TOKEN": "x"}) == ()
    # Near misses of every real marker name must not match either.
    near = {f"{marker}_X": "1" for marker in EXPECTED_MARKERS.values()}
    near.update({marker[:-1]: "1" for marker in EXPECTED_MARKERS.values()})
    near.update({"X" + marker: "1" for marker in EXPECTED_MARKERS.values()})
    assert markers_present(near) == ()
    # And the real name alone does match.
    assert [s.name for s in markers_present({"CLAUDECODE": "1"})] == ["claude"]


def test_markers_present_honours_a_required_value(monkeypatch):
    spec = RunnerSpec("valued", "runner:valued", (("VALUED_MARKER", "yes"),), "marker")
    monkeypatch.setitem(RUNNERS, "valued", spec)
    assert "valued" not in {s.name for s in markers_present({"VALUED_MARKER": "no"})}
    assert "valued" in {s.name for s in markers_present({"VALUED_MARKER": "yes"})}


def test_codex_has_no_marker_and_is_own_file():
    assert RUNNERS["codex"].markers == ()
    assert RUNNERS["codex"].isolation == "own-file"
    assert RUNNERS["codex"].principal == "runner:codex"
    # No environment makes codex look present.
    everything = {name: "1" for markers in EXPECTED_MARKERS.values() for name in (markers,)}
    assert "codex" not in {s.name for s in markers_present(everything)}


def test_no_spec_exists_for_agy_or_opencode():
    assert "agy" not in RUNNERS
    assert "opencode" not in RUNNERS
    assert not any(spec.principal in {"runner:agy", "runner:opencode"} for spec in RUNNERS.values())


def test_no_runner_is_classed_blocked():
    assert all(spec.isolation in {"marker", "own-file"} for spec in RUNNERS.values())


# --------------------------------------------------------------------------
# catalog agent matrix
# --------------------------------------------------------------------------


def test_catalog_files_are_byte_identical():
    root = (REPO_ROOT / "mcp_catalog.yaml").read_bytes()
    packaged = (REPO_ROOT / "src" / "dopemux" / "mcp" / "default_catalog.yaml").read_bytes()
    assert root == packaged


def test_every_agent_matrix_has_the_nine_keys():
    # The plan's test name says nine; C14 dropped AGY ("no agy key"), leaving the
    # six existing keys plus grok and commandcode: eight.
    expected = {"claude", "codex", "opencode", "gemini", "copilot", "chatgpt", "grok", "commandcode"}
    matrices = _matrices()
    assert matrices, "no agents matrix found"
    for name, matrix in matrices.items():
        assert set(matrix) == expected, name
        assert "agy" not in matrix, name


def test_new_runners_get_only_the_memory_rows():
    for name, matrix in _matrices().items():
        for runner in ("grok", "commandcode"):
            want = "full" if name in MEMORY_SERVERS else "none"
            assert matrix[runner] == want, f"{name}.{runner}"


def test_copilot_memory_rows_are_full_and_its_other_rows_unchanged():
    for name, matrix in _matrices().items():
        if name in MEMORY_SERVERS:
            assert matrix["copilot"] == "full", name
        else:
            assert matrix["copilot"] in {"read-plane", "none"}, name


def test_opencode_and_codex_memory_rows_are_unchanged():
    matrices = _matrices()
    for name in MEMORY_SERVERS:
        assert matrices[name]["opencode"] == "read-plane", name
        assert matrices[name]["codex"] == "full", name
        assert matrices[name]["claude"] == "full", name
        assert matrices[name]["chatgpt"] == "facade", name


# --------------------------------------------------------------------------
# .gitignore
# --------------------------------------------------------------------------


@pytest.fixture()
def tmp_repo(tmp_path: Path) -> Path:
    if shutil.which("git") is None:
        pytest.skip("git is not installed")
    repo = tmp_path / "repo"
    repo.mkdir()
    shutil.copyfile(REPO_ROOT / ".gitignore", repo / ".gitignore")
    env = _git_env(tmp_path)
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env=env, capture_output=True)
    return repo


def _git_env(tmp_path: Path) -> Dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(
        {
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "HOME": str(tmp_path),
        }
    )
    return env


def _ignored(repo: Path, path: str) -> bool:
    result = subprocess.run(
        ["git", "-C", str(repo), "check-ignore", "-q", path],
        env=_git_env(repo.parent),
        capture_output=True,
    )
    assert result.returncode in {0, 1}, result.stderr
    return result.returncode == 0


def test_gitignore_tracks_only_the_two_grok_files(tmp_repo):
    # .grok/config.toml and .grok/hooks/dopemux.json tracked; the rest of .grok/ ignored.
    assert not _ignored(tmp_repo, ".grok/config.toml")
    assert not _ignored(tmp_repo, ".grok/hooks/dopemux.json")
    assert _ignored(tmp_repo, ".grok/sessions/x")
    assert _ignored(tmp_repo, ".grok/hooks/other.json")
    assert _ignored(tmp_repo, ".grok/config.toml.bak")
    assert _ignored(tmp_repo, ".grok/state.json")


def test_gitignore_has_the_exact_grok_block():
    lines = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".grok/" not in lines
    start = lines.index(".grok/*")
    assert lines[start : start + 5] == [
        ".grok/*",
        "!.grok/config.toml",
        "!.grok/hooks/",
        ".grok/hooks/*",
        "!.grok/hooks/dopemux.json",
    ]

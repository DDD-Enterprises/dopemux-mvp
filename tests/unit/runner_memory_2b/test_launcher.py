"""W04: scripts/runner/dopemux-run.sh and the constant launch string (plan Task 4).

The launcher finds the repo's Python (its own .venv, else the main checkout's
.venv with PYTHONPATH set to the worktree's src) and never uses `python` from PATH.
--fail-open exits 0 silently when it finds none; --fail-closed exits 2 naming the fix.

Every test builds its own temporary git repositories and fake interpreters, so none
depends on this checkout having or lacking a .venv.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path
from typing import Dict, List, Optional

import pytest

from dopemux.commands import mcp_commands

REPO_ROOT = Path(__file__).resolve().parents[3]
LAUNCHER_SOURCE = REPO_ROOT / "scripts" / "runner" / "dopemux-run.sh"

# T03: a constant, nothing interpolated.
LAUNCH_STRING = (
    'exec "$(git rev-parse --show-toplevel)/scripts/runner/dopemux-run.sh" '
    "--fail-closed -- -m dopemux.mcp.http_stdio_bridge \"$@\""
)

FAKE_PYTHON = """#!/bin/sh
printf 'ARGV=%s\\n' "$*"
printf 'PYTHONPATH=%s\\n' "${PYTHONPATH-}"
printf 'ME=%s\\n' "$0"
"""

PATH_PYTHON = """#!/bin/sh
echo PATH-PYTHON-WAS-USED
"""


def _exe(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def _git_env(home: Path) -> Dict[str, str]:
    return {
        "HOME": str(home),
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.invalid",
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
    }


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, env=_git_env(cwd.parent), check=True, capture_output=True)


@pytest.fixture
def fixture_repo(tmp_path: Path) -> Path:
    """A throwaway git checkout that carries the launcher under test; no .venv."""
    root = tmp_path / "main"
    root.mkdir()
    _git(root, "init", "-q")
    target = root / "scripts" / "runner" / "dopemux-run.sh"
    target.parent.mkdir(parents=True)
    shutil.copy2(LAUNCHER_SOURCE, target)
    _git(root, "add", "scripts")
    _git(root, "commit", "-q", "-m", "launcher")
    return root


@pytest.fixture
def fixture_worktree(fixture_repo: Path, tmp_path: Path) -> Path:
    """A linked worktree of `fixture_repo`; its main checkout is `fixture_repo`."""
    wt = tmp_path / "wt"
    _git(fixture_repo, "worktree", "add", "-q", str(wt), "-b", "wt-branch")
    return wt


@pytest.fixture
def bin_dir(tmp_path: Path) -> Path:
    """A PATH directory holding a decoy `python` and `python3`."""
    decoy = tmp_path / "decoy-bin"
    _exe(decoy / "python", PATH_PYTHON)
    _exe(decoy / "python3", PATH_PYTHON)
    return decoy


def _run(
    cwd: Path,
    args: List[str],
    bin_dir: Optional[Path] = None,
    *,
    extra_env: Optional[Dict[str, str]] = None,
    launcher: Optional[Path] = None,
) -> subprocess.CompletedProcess:
    git_dir = str(Path(shutil.which("git") or "/usr/bin/git").parent)
    path = ":".join(([str(bin_dir)] if bin_dir else []) + [git_dir, "/usr/bin", "/bin"])
    env = {"PATH": path, "HOME": str(cwd.parent)}
    env.update(extra_env or {})
    script = launcher or (cwd / "scripts" / "runner" / "dopemux-run.sh")
    return subprocess.run([str(script), *args], cwd=cwd, env=env, capture_output=True, text=True, timeout=30)


def _facts(proc: subprocess.CompletedProcess) -> Dict[str, str]:
    return dict(line.split("=", 1) for line in proc.stdout.splitlines() if "=" in line)


BRIDGE_ARGS = ["--", "-m", "dopemux.mcp.http_stdio_bridge", "--server", "dope-memory"]


# --------------------------------------------------------------------------
# the script file
# --------------------------------------------------------------------------


def test_the_launcher_is_posix_sh_executable_and_passes_sh_n():
    assert LAUNCHER_SOURCE.is_file()
    assert os.access(LAUNCHER_SOURCE, os.X_OK)
    assert LAUNCHER_SOURCE.read_text().startswith("#!/bin/sh\n")
    assert subprocess.run(["sh", "-n", str(LAUNCHER_SOURCE)], capture_output=True).returncode == 0


# --------------------------------------------------------------------------
# interpreter choice
# --------------------------------------------------------------------------


def test_launcher_prefers_the_worktree_venv(fixture_repo, fixture_worktree, bin_dir):
    _exe(fixture_repo / ".venv" / "bin" / "python", FAKE_PYTHON)  # the main checkout also has one
    _exe(fixture_worktree / ".venv" / "bin" / "python", FAKE_PYTHON)

    proc = _run(fixture_worktree, ["--fail-closed", *BRIDGE_ARGS], bin_dir)

    assert proc.returncode == 0, proc.stderr
    facts = _facts(proc)
    assert os.path.realpath(facts["ME"]) == os.path.realpath(fixture_worktree / ".venv" / "bin" / "python")
    assert facts["ARGV"] == "-m dopemux.mcp.http_stdio_bridge --server dope-memory"
    assert facts["PYTHONPATH"] == ""
    assert "PATH-PYTHON" not in proc.stdout


def test_launcher_uses_the_venv_of_a_plain_checkout(fixture_repo, bin_dir):
    _exe(fixture_repo / ".venv" / "bin" / "python", FAKE_PYTHON)

    proc = _run(fixture_repo, ["--fail-closed", *BRIDGE_ARGS], bin_dir)

    assert proc.returncode == 0, proc.stderr
    assert os.path.realpath(_facts(proc)["ME"]) == os.path.realpath(fixture_repo / ".venv" / "bin" / "python")
    assert _facts(proc)["PYTHONPATH"] == ""


def test_launcher_falls_back_to_the_main_checkout_venv_with_pythonpath(fixture_repo, fixture_worktree, bin_dir):
    _exe(fixture_repo / ".venv" / "bin" / "python", FAKE_PYTHON)  # the worktree has no .venv

    proc = _run(fixture_worktree, ["--fail-closed", *BRIDGE_ARGS], bin_dir)

    assert proc.returncode == 0, proc.stderr
    facts = _facts(proc)
    assert os.path.realpath(facts["ME"]) == os.path.realpath(fixture_repo / ".venv" / "bin" / "python")
    assert os.path.realpath(facts["PYTHONPATH"]) == os.path.realpath(fixture_worktree / "src")


def test_launcher_prepends_to_an_existing_pythonpath_on_the_fallback(fixture_repo, fixture_worktree):
    _exe(fixture_repo / ".venv" / "bin" / "python", FAKE_PYTHON)

    proc = _run(fixture_worktree, ["--fail-closed", *BRIDGE_ARGS], extra_env={"PYTHONPATH": "/already/here"})

    parts = _facts(proc)["PYTHONPATH"].split(":")
    assert os.path.realpath(parts[0]) == os.path.realpath(fixture_worktree / "src")
    assert parts[1:] == ["/already/here"]


def test_launcher_passes_every_argument_through_unchanged(fixture_repo):
    _exe(fixture_repo / ".venv" / "bin" / "python", FAKE_PYTHON)
    sneaky = "a b;$(touch pwned)"

    proc = _run(fixture_repo, ["--fail-closed", "--", "-m", "mod", sneaky])

    assert _facts(proc)["ARGV"] == f"-m mod {sneaky}"
    assert not (fixture_repo / "pwned").exists()


# --------------------------------------------------------------------------
# no interpreter
# --------------------------------------------------------------------------


def test_launcher_fail_open_exits_0_silently_without_an_interpreter(fixture_repo, bin_dir):
    proc = _run(fixture_repo, ["--fail-open", *BRIDGE_ARGS], bin_dir)

    assert proc.returncode == 0
    assert proc.stdout == "" and proc.stderr == ""


def test_launcher_fail_closed_exits_2_with_a_message(fixture_repo, bin_dir):
    proc = _run(fixture_repo, ["--fail-closed", *BRIDGE_ARGS], bin_dir)

    assert proc.returncode == 2
    assert proc.stdout == ""
    assert ".venv" in proc.stderr and "uv sync" in proc.stderr  # names the fix


def test_launcher_outside_a_git_checkout_still_honours_the_mode(tmp_path, bin_dir):
    plain = tmp_path / "plain"
    plain.mkdir()
    launcher = tmp_path / "copy" / "dopemux-run.sh"
    launcher.parent.mkdir()
    shutil.copy2(LAUNCHER_SOURCE, launcher)

    closed = _run(plain, ["--fail-closed", *BRIDGE_ARGS], bin_dir, launcher=launcher)
    opened = _run(plain, ["--fail-open", *BRIDGE_ARGS], bin_dir, launcher=launcher)

    assert closed.returncode == 2 and closed.stderr.strip()
    assert opened.returncode == 0 and opened.stdout == "" and opened.stderr == ""


def test_launcher_never_uses_python_from_path(fixture_repo, fixture_worktree, bin_dir):
    # No venv anywhere; a decoy `python` and `python3` sit first on PATH.
    for repo in (fixture_repo, fixture_worktree):
        for mode in ("--fail-open", "--fail-closed"):
            proc = _run(repo, [mode, *BRIDGE_ARGS], bin_dir)
            assert "PATH-PYTHON-WAS-USED" not in proc.stdout + proc.stderr
            assert proc.returncode == (0 if mode == "--fail-open" else 2)


def test_launcher_ignores_a_venv_python_that_is_not_executable(fixture_repo, bin_dir):
    broken = fixture_repo / ".venv" / "bin" / "python"
    broken.parent.mkdir(parents=True)
    broken.write_text(FAKE_PYTHON)  # present, mode 0644

    proc = _run(fixture_repo, ["--fail-closed", *BRIDGE_ARGS], bin_dir)

    assert proc.returncode == 2 and "ARGV=" not in proc.stdout


@pytest.mark.parametrize("args", [[], ["--fail-sideways", "--", "x"], ["--fail-open"], ["--fail-open", "x"]])
def test_launcher_rejects_a_bad_call_without_launching_anything(fixture_repo, args):
    _exe(fixture_repo / ".venv" / "bin" / "python", FAKE_PYTHON)

    proc = _run(fixture_repo, args)

    assert proc.returncode == 64
    assert "ARGV=" not in proc.stdout
    assert "usage" in proc.stderr.lower()


# --------------------------------------------------------------------------
# the constant launch string
# --------------------------------------------------------------------------


def test_the_memory_bridge_command_is_sh_with_a_constant_launch_string():
    command, args = mcp_commands._memory_bridge_command("conport", "runner:codex")

    assert command == "sh"
    assert args == ["-c", LAUNCH_STRING, "dopemux-run", "--server", "conport", "--principal", "runner:codex"]


def test_the_launch_string_is_identical_for_every_server_and_principal():
    strings = {
        mcp_commands._memory_bridge_command(server, principal)[1][1]
        for server in ("conport", "dope-memory")
        for principal in ("runner:codex", "runner:grok", None)
    }

    assert strings == {LAUNCH_STRING}
    assert "{" not in LAUNCH_STRING.replace('"$@"', "")  # no format fields
    for text in ("conport", "dope-memory", "runner:"):
        assert text not in LAUNCH_STRING


def test_the_principal_is_left_out_when_none():
    _command, args = mcp_commands._memory_bridge_command("dope-memory", None)

    assert args == ["-c", LAUNCH_STRING, "dopemux-run", "--server", "dope-memory"]
    assert "--principal" not in args


def test_the_launch_string_starts_the_bridge_through_the_launcher(fixture_repo):
    _exe(fixture_repo / ".venv" / "bin" / "python", FAKE_PYTHON)
    command, args = mcp_commands._memory_bridge_command("dope-memory", "runner:grok")

    git_dir = str(Path(shutil.which("git") or "/usr/bin/git").parent)
    proc = subprocess.run(
        [command, *args],
        cwd=fixture_repo,
        env={"PATH": f"{git_dir}:/usr/bin:/bin", "HOME": str(fixture_repo.parent)},
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert proc.returncode == 0, proc.stderr
    assert _facts(proc)["ARGV"] == "-m dopemux.mcp.http_stdio_bridge --server dope-memory --principal runner:grok"


def test_the_launch_string_fails_closed_with_exit_2_when_there_is_no_interpreter(fixture_repo):
    command, args = mcp_commands._memory_bridge_command("dope-memory", "runner:grok")

    git_dir = str(Path(shutil.which("git") or "/usr/bin/git").parent)
    proc = subprocess.run(
        [command, *args],
        cwd=fixture_repo,
        env={"PATH": f"{git_dir}:/usr/bin:/bin", "HOME": str(fixture_repo.parent)},
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert proc.returncode == 2
    assert proc.stdout == "" and "uv sync" in proc.stderr

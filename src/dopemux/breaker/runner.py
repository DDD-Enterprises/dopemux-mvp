"""Run one candidate test file against one tree, in a scrubbed sandbox."""

from __future__ import annotations

import functools
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from .trees import BreakerError

_ENV_ALLOWLIST: tuple[str, ...] = ("PATH", "LANG", "LC_ALL", "LC_CTYPE", "TZ")
# A speed knob for targets that need no autoloaded pytest plugins.
_ENV_ALLOWLIST += ("PYTEST_DISABLE_PLUGIN_AUTOLOAD",)
_INI_FILES = ("pytest.ini", ".pytest.ini", "pyproject.toml", "tox.ini", "setup.cfg")
_PRECEDENCE = {"started": 0, "passed": 1, "skipped": 2, "failed": 3, "error": 4}


@dataclass(frozen=True)
class NodeResult:
    node: str
    outcome: str  # passed | failed | error | skipped | timeout
    signature: str = ""
    missing_module: str | None = None  # set when an import failure was involved
    interface_only: bool = False  # only the test uses a removed name or signature
    import_error: str = ""  # the import failure's own words
    detail: str = ""  # last lines of the traceback


@dataclass(frozen=True)
class RunResult:
    nodes: tuple[NodeResult, ...]
    timed_out: bool
    isolated: bool
    ran_project: bool
    read_source: bool
    returncode: int | None
    duration: float


_NO_NETWORK: tuple[tuple[str, ...], ...] = (
    ("unshare", "-rn"),  # Linux
    ("sandbox-exec", "-p", "(version 1)(allow default)(deny network*)"),  # macOS
)


@functools.cache
def network_block() -> tuple[str, ...]:
    """The command prefix that cuts a test off the network, or () if none works."""
    for command in _NO_NETWORK:
        try:
            done = subprocess.run([*command, "true"], capture_output=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if done.returncode == 0:
            return command
    return ()


def check_python(python: str) -> str:
    """Return the interpreter's version, requiring that it can import pytest."""
    code = "import pytest, platform; print(platform.python_version())"
    try:
        done = subprocess.run(
            [python, "-c", code], capture_output=True, text=True, timeout=60
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise BreakerError(f"cannot run {python}: {exc}") from exc
    if done.returncode != 0:
        raise BreakerError(f"{python} cannot import pytest: {done.stderr.strip()}")
    return done.stdout.strip()


def import_roots(tree: Path) -> list[Path]:
    return [p for p in (tree / "src", tree) if p.is_dir()]


def service_roots(tree: Path) -> list[Path]:
    """Searched last, so ``services/x/mcp`` cannot hide the installed ``mcp``."""
    return [p for p in sorted((tree / "services").glob("[!._]*")) if p.is_dir()]


def _read_results(path: Path, timed_out: bool) -> tuple[list[NodeResult], dict]:
    nodes: dict[str, dict] = {}
    flags = {"ran_project": False, "read_source": False}
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    for line in lines:
        try:
            record = json.loads(line)
        except ValueError:
            continue  # a line cut short by the kill
        for flag in flags:
            flags[flag] |= record[flag]
        seen = nodes.get(record["node"])
        if (
            seen is None
            or _PRECEDENCE[record["outcome"]] > _PRECEDENCE[seen["outcome"]]
        ):
            nodes[record["node"]] = record
    results = []
    for name, record in sorted(nodes.items()):
        outcome = record["outcome"]
        if outcome == "started":
            outcome = "timeout" if timed_out else "error"
        extra = ("missing_module", "interface_only", "import_error", "detail")
        found = {key: record[key] for key in extra if key in record}
        results.append(NodeResult(name, outcome, record["signature"], **found))
    return results, flags


def _run_once(
    tree: Path, test_file: Path, python: str, timeout: float, network: bool
) -> RunResult:
    scratch = Path(tempfile.mkdtemp(prefix="_breaker_", dir=tree))
    try:
        with tempfile.TemporaryDirectory() as private:
            outside = Path(private)
            (outside / "home").mkdir()
            (outside / "tmp").mkdir()
            shutil.copy(Path(__file__).with_name("probe.py"), outside / "_probe.py")
            target = scratch / "test_breaker_candidate.py"
            shutil.copy(test_file, target)
            if not any((tree / name).exists() for name in _INI_FILES):
                (scratch / "pytest.ini").write_text("[pytest]\n")
            results = outside / "results.jsonl"
            env = {k: os.environ[k] for k in _ENV_ALLOWLIST if k in os.environ}
            env.update(
                HOME=str(outside / "home"),
                TMPDIR=str(outside / "tmp"),
                PYTHONPATH=os.pathsep.join(map(str, [*import_roots(tree), outside])),
                PYTHONDONTWRITEBYTECODE="1",
                BREAKER_LAST=os.pathsep.join(map(str, service_roots(tree))),
                BREAKER_OUT=str(results),
                BREAKER_TREE=str(tree),
                BREAKER_SCRATCH=str(scratch),
            )
            isolation = () if network else network_block()
            command = [*isolation, python, "-m", "pytest", str(target), "-q"]
            command += ["-o", "addopts=", "-p", "no:cacheprovider", "-p", "_probe"]
            command += ["--import-mode=importlib", f"--rootdir={tree}"]
            command += [f"--confcutdir={tree}", f"--basetemp={outside / 'pytest'}"]
            started = time.monotonic()
            log = outside / "output.log"
            with log.open("wb") as output:
                process = subprocess.Popen(
                    command,
                    cwd=tree,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=output,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
                timed_out = False
                try:
                    process.wait(timeout)
                except subprocess.TimeoutExpired:
                    timed_out = True
                finally:
                    try:  # also reaps stragglers after a normal exit
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    process.wait()
            duration = time.monotonic() - started
            nodes, flags = _read_results(results, timed_out)
            unfinished = timed_out and not any(n.outcome == "timeout" for n in nodes)
            if unfinished or (not nodes and not timed_out):
                tail = log.read_text(errors="replace").strip().splitlines()[-1:]
                outcome = "timeout" if timed_out else "error"
                signature = "" if timed_out else " ".join(tail)[:400]
                nodes.append(NodeResult("<collection>", outcome, signature))
            return RunResult(
                tuple(nodes),
                timed_out,
                bool(isolation),
                flags["ran_project"],
                flags["read_source"],
                None if timed_out else process.returncode,
                round(duration, 3),
            )
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def run_test(
    tree: Path,
    test_file: Path,
    *,
    python: str = sys.executable,
    timeout: float = 120,
    repeats: int = 3,
    network: bool = False,
) -> list[RunResult]:
    """Run ``test_file`` inside ``tree`` ``repeats`` times."""
    tree = Path(tree).resolve()
    if not tree.is_dir() or not Path(test_file).is_file():
        raise BreakerError(f"missing tree or test file: {tree}, {test_file}")
    if repeats < 1:
        raise BreakerError("repeats must be at least 1")
    return [
        _run_once(tree, Path(test_file), python, timeout, network)
        for _ in range(repeats)
    ]

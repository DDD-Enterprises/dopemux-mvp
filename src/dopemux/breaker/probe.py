"""Pytest plugin loaded inside the sandbox with ``-p``. Self-contained on purpose.

Appends JSON lines to the results file: node starts, node reports (with a
normalised failure signature), and whether the candidate test read tree source.
"""

from __future__ import annotations

import json
import os
import re
import sys
import sysconfig
from pathlib import Path
from typing import Any

import pytest

sys.path += [p for p in os.environ.pop("BREAKER_LAST").split(os.pathsep) if p]
_OUT = os.environ.pop("BREAKER_OUT")
_TREE = os.path.realpath(os.environ.pop("BREAKER_TREE"))
_SCRATCH = os.path.realpath(os.environ.pop("BREAKER_SCRATCH"))
_STDLIB = os.path.realpath(sysconfig.get_path("stdlib"))
_state = {"ran_project": False, "read_source": False}

_NORMALISE = (
    (r"(?:[A-Za-z]:)?(?:/[\w.\-+@]+){2,}/?", "<path>"),
    (r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", "<hex>"),
    (r"\b0x[0-9a-fA-F]+\b|\b(?=[a-f]*\d)[0-9a-f]{8,}\b", "<hex>"),
    (r"\d{4}-\d\d-\d\d(?:[T ]\d\d:\d\d(?::\d\d(?:\.\d+)?)?Z?)?", "<time>"),
    (r"\b\d\d:\d\d:\d\d(?:\.\d+)?|\b\d+(?:\.\d+)?\s?(?:ms|us|ns|s)\b", "<time>"),
    (r"\d+(?:\.\d+)?", "<n>"),
)


def _relative(filename: str) -> str | None:
    """Path inside the tree (test scratch and installed packages excluded)."""
    path = os.path.realpath(filename)
    if not path.startswith(_TREE + os.sep) or path.startswith(_SCRATCH + os.sep):
        return None
    relative = os.path.relpath(path, _TREE)
    return None if "site-packages" in Path(relative).parts else relative


def _is_project_code(filename: str) -> bool:
    relative = _relative(filename)
    return relative is not None and os.path.basename(relative) != "conftest.py"


def _runs_project(command: Any, cwd: Any) -> bool:
    """A command line that names a file in the tree, or ``-m`` a module in it."""
    if isinstance(command, (str, bytes, os.PathLike)):
        command = [command]
    words = [os.fsdecode(word) for word in command]
    here = os.fsdecode(cwd or os.getcwd())
    paths = [os.path.join(here, word) for word in words]
    for flag, module in zip(words, words[1:]):
        if flag == "-m":
            parts = module.split(".")
            for root in (here, *sys.path):
                stem = os.path.join(root, *parts)
                paths += [f"{stem}.py", os.path.join(stem, "__main__.py")]
    return any(os.path.isfile(p) and _is_project_code(p) for p in paths)


def _audit(event: str, args: tuple) -> None:
    """Flag a ``.py`` read whose nearest non-stdlib caller is the candidate test.

    Also notes project code run by path or as a command, which never appears in
    ``sys.modules``.
    """
    if event == "exec" and _is_project_code(getattr(args[0], "co_filename", "/")):
        _state["ran_project"] = True
    if event == "subprocess.Popen" and _runs_project(args[1], args[2]):
        _state["ran_project"] = True
    if event != "open" or not isinstance(args[0], str) or not args[0].endswith(".py"):
        return
    if _relative(args[0]) is None:
        return
    frame: Any = sys._getframe(1)
    while frame is not None:
        name = frame.f_code.co_filename
        if name.startswith(("<frozen importlib", "<frozen runpy")):
            return
        if not name.startswith(("<", _STDLIB + os.sep)) or "site-packages" in name:
            if os.path.realpath(name).startswith(_SCRATCH + os.sep):
                _state["read_source"] = True
            return
        frame = frame.f_back


def _emit(record: dict[str, Any]) -> None:
    if not _state["ran_project"]:
        _state["ran_project"] = any(
            _is_project_code(file)
            for module in list(sys.modules.values())
            if isinstance(file := getattr(module, "__file__", None), str)
        )
    with open(_OUT, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({**record, **_state}) + "\n")


def _node(nodeid: str) -> str:
    return nodeid.split("::", 1)[1] if "::" in nodeid else "<collection>"


def _signature(exc: BaseException) -> str:
    frame = ""
    trace = exc.__traceback__
    while trace is not None:
        code = trace.tb_frame.f_code
        if relative := _relative(code.co_filename):
            frame = f"{relative}:{code.co_name}"
        elif os.path.realpath(code.co_filename).startswith(_SCRATCH + os.sep):
            frame = f"<test>:{code.co_name}"
        if _is_project_code(code.co_filename):
            _state["ran_project"] = True
        trace = trace.tb_next
    message = str(exc).replace(_TREE, "<tree>")
    for pattern, token in _NORMALISE:
        message = re.sub(pattern, token, message)
    return f"{type(exc).__name__}|{frame}|{' '.join(message.split())[:400]}"


def _import_problem(exc: BaseException | None) -> dict[str, Any]:
    """Find an import failure anywhere in the exception chain."""
    seen: set[int] = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        if isinstance(exc, ImportError):
            text = f"{type(exc).__name__}: {exc}".replace(_TREE, "<tree>")
            return {
                "missing_module": (exc.name or "").split(".")[0],
                "import_error": " ".join(text.split())[:99],
            }
        if "async def functions are not natively supported" in str(exc):
            return {"missing_module": ""}
        exc = exc.__cause__ or exc.__context__
    return {}


def _interface_only(exc: BaseException) -> bool:
    """The test itself used a project name or signature that is no longer there.

    When code in the tree still uses it, the last frame is in the tree instead.
    """
    where = _signature(exc).split("|")[1]
    if not where.startswith("<test>:"):
        return False
    message = str(exc)
    if isinstance(exc, ImportError):
        return True
    if isinstance(exc, TypeError):
        return (
            re.search(r"\(\) (?:got an unexpected|missing|takes) ", message) is not None
        )
    if not isinstance(exc, AttributeError) or message.startswith("'NoneType'"):
        return False
    owner = exc.obj
    if owner is None or isinstance(owner, (type, type(sys))):
        return True  # monkeypatch and mock raise without setting ``obj``
    home = sys.modules.get(type(owner).__module__)
    return _is_project_code(getattr(home, "__file__", None) or "/")


def _failure(
    node: str, outcome: str, exc: BaseException | None, report: Any = None
) -> None:
    record: dict[str, Any] = {"node": node, "outcome": outcome, "signature": ""}
    if report is not None:  # the end of the traceback, for people to read
        lines = report.longreprtext.splitlines()[-12:]
        record["detail"] = "\n".join(line[:300] for line in lines)
    if exc is not None:
        record.update(signature=_signature(exc), **_import_problem(exc))
        record["interface_only"] = _interface_only(exc)
    _emit(record)


def pytest_configure() -> None:
    sys.addaudithook(_audit)


def pytest_runtest_logstart(nodeid: str) -> None:
    _emit({"node": _node(nodeid), "outcome": "started", "signature": ""})


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: Any, call: Any) -> Any:
    report = (yield).get_result()
    exc = call.excinfo.value if call.excinfo else None
    if report.skipped:
        _failure(_node(item.nodeid), "skipped", None)
    elif report.failed:
        outcome = "failed" if report.when == "call" else "error"
        _failure(_node(item.nodeid), outcome, exc, report)
    elif report.when == "call":
        _failure(_node(item.nodeid), "passed", None)


def pytest_exception_interact(node: Any, call: Any, report: Any) -> None:
    if isinstance(report, pytest.CollectReport):
        _failure(_node(node.nodeid), "error", call.excinfo.value)


def pytest_collectreport(report: Any) -> None:
    if report.skipped:
        _failure(_node(report.nodeid), "skipped", None)

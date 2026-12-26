"""Static checks: does the test assert on source text, and is the quote real."""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Any, Mapping

MIN_QUOTE = 20
MIN_ENTRY = 8
_DOC_SUFFIXES = (".md", ".rst", ".txt", ".adoc", ".yaml", ".yml", ".json", ".toml")
_READERS = ("open", "read_text", "read_bytes", "getline", "getlines")
_GETSOURCE = ("getsource", "getsourcelines")


def reads_source_text(test_source: str) -> bool:
    """AST half of the rule; the probe's audit hook catches computed paths."""
    try:
        module = ast.parse(test_source)
    except SyntaxError:
        return False
    for node in ast.walk(module):
        if isinstance(node, ast.ImportFrom) and node.module == "inspect":
            if any(alias.name in _GETSOURCE for alias in node.names):
                return True
        if isinstance(node, ast.Attribute) and node.attr in _GETSOURCE:
            return True
        if isinstance(node, ast.Call):
            func = node.func
            name = getattr(func, "attr", getattr(func, "id", ""))
            if name not in _READERS:
                continue
            parts = list(ast.walk(node))
            if any(isinstance(p, ast.Name) and p.id == "tmp_path" for p in parts):
                continue
            if any(
                isinstance(p, ast.Constant) and str(p.value).endswith(".py")
                for p in parts
            ):
                return True
    return False


def _squash(text: str) -> str:
    return " ".join(text.split())


def _documentation(path: Path) -> list[str]:
    """Doc files whole; for Python only docstrings and help/description strings."""
    if path.suffix in _DOC_SUFFIXES:
        return [path.read_text(errors="replace")]
    if path.suffix != ".py":
        return []
    try:
        module = ast.parse(path.read_bytes())
    except (SyntaxError, ValueError):
        return []
    texts = []
    for node in ast.walk(module):
        if isinstance(
            node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            texts.append(ast.get_docstring(node) or "")
        if isinstance(node, ast.keyword) and node.arg in ("help", "description"):
            if isinstance(node.value, ast.Constant):
                texts.append(str(node.value.value))
    return texts


def quote_is_real(claim: Mapping[str, Any], head_tree: Path, pr_text: str) -> bool:
    quote = _squash(str(claim.get("quote") or ""))
    if len(quote) < MIN_QUOTE:
        return False
    source = claim.get("quote_source")
    texts = [pr_text] if source in (None, "pr") else []
    # ``quote_path`` names another file at head when the promise is not in ``file``.
    named = claim.get("quote_path") or claim.get("file")
    if source in (None, "path") and named:
        root = head_tree.resolve()
        path = (root / str(named)).resolve()
        if path.is_relative_to(root) and path.is_file():
            texts += _documentation(path)
    return any(quote in _squash(text) for text in texts)


_MAIN_GUARD = re.compile(r"^if __name__ == [\"']__main__[\"']:", re.MULTILINE)
_TEST_PATH = re.compile(
    r"(^|/)(tests?|__tests__)/|(^|/)(test_[^/]*|[^/]*_test|conftest)\.py$"
)


def entry_is_real(claim: Mapping[str, Any], head_tree: Path) -> bool:
    """The claim names non-test code at head that reaches the fault.

    ``entry`` is ``{"path": ..., "text": ...}``: a file that calls, runs or
    configures the changed code, and the words in it that do so. This proves the
    caller exists, not that the fault happens there; a person still reads that.
    """
    return claim.get("entry") is not None and not entry_problem(claim, head_tree)


def entry_problem(claim: Mapping[str, Any], head_tree: Path) -> str:
    """Why the claim's entry is not accepted; empty if it is, or there is none."""
    entry = claim.get("entry")
    if entry is None:
        return ""
    if not isinstance(entry, Mapping):
        return "it needs a path and a text"
    name, text = str(entry.get("path") or ""), _squash(str(entry.get("text") or ""))
    root = head_tree.resolve()
    path = (root / name).resolve()
    if not name or not path.is_relative_to(root) or not path.is_file():
        return "no such file at the new version"
    relative = path.relative_to(root).as_posix()
    if _TEST_PATH.search(relative):
        return "the file is a test"
    source = path.read_text(encoding="utf-8", errors="replace")
    if relative == str(claim.get("file") or "") and not _MAIN_GUARD.search(source):
        return "it is the changed file itself"  # unless people run it as a script
    if len(text) < MIN_ENTRY:
        return f"the text is under {MIN_ENTRY} characters"
    return "" if text in _squash(source) else "the text isn't in that file"

"""Static checks: does the test assert on source text, and is the quote real."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any, Mapping

MIN_QUOTE = 20
_DOC_SUFFIXES = (".md", ".rst", ".txt", ".adoc")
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
    if source in (None, "path") and claim.get("file"):
        root = head_tree.resolve()
        path = (root / str(claim["file"])).resolve()
        if path.is_relative_to(root) and path.is_file():
            texts += _documentation(path)
    return any(quote in _squash(text) for text in texts)

"""Bug finder: prove a reviewer's suspicions, then recheck until each is closed.

All state lives in files under one folder outside the repository, which is only read.
"""

from __future__ import annotations

import hashlib
import json
import re
import shlex
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from .checks import entry_problem
from .judge import judge, nodes_pass
from .runner import check_python, network_block
from .trees import (
    DEFAULT_EXCLUDES,
    BreakerError,
    _excluded,
    _git,
    materialize,
    resolve_sha,
    tree_digest,
)

MIN_REASON = 20
_NAME = re.compile(r"[A-Za-z0-9._-]+")
_KINDS = {  # worst first; None is unused code
    "regression": "worked before",
    "broken_promise": "breaks a promise",
    None: "nothing uses it yet",
}
_STATES = ("open", "answered", "fixed")
_HINTS = {
    "missing_quote": "quote 20+ characters from PR.md, docs, config or docstrings; "
    "comments and plain strings don't count"
}


def _load(path: Path) -> Any:
    """The JSON object in ``path``, or None when there is no such file."""
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _write(path: Path, text: str) -> None:
    path.unlink(missing_ok=True)  # never write through a link a suspect left behind
    path.write_text(text, encoding="utf-8")


def _save(path: Path, data: dict[str, Any]) -> None:
    _write(path, json.dumps(data, indent=2, sort_keys=True) + "\n")


def _change(folder: Path) -> Any:
    if change := _load(folder / "change.json"):
        return change
    raise BreakerError(f"not a bug finder folder, run start first: {folder}")


def start(
    repo: Path,
    base: str,
    head: str,
    folder: Path,
    *,
    pr_text: Path | None = None,
) -> list[str]:
    """Set up ``folder``; returns warnings about what will not be reviewed."""
    root = Path(_git(repo, "rev-parse", "--show-toplevel")).resolve()
    folder = folder.resolve()
    if folder.is_relative_to(root):
        raise BreakerError(f"--dir must be outside the repository: {root}")
    if folder.exists() and any(folder.iterdir()):
        raise BreakerError(f"--dir must be new or empty: {folder}")
    head_sha = resolve_sha(root, head)
    # Only this branch's work: what others merged into the base is not reviewed.
    base_sha = _git(root, "merge-base", resolve_sha(root, base), head_sha)
    if base_sha == head_sha:
        raise BreakerError(f"nothing to review: {head} holds no commits beyond {base}")
    if pr_text:
        text = pr_text.read_text(encoding="utf-8")
    else:
        span = f"{base_sha}..{head_sha}"
        text = _git(root, "log", "--reverse", "--format=%B", span) + "\n"

    materialize(root, base_sha, folder / "base")
    materialize(root, head_sha, folder / "head")
    _write(folder / "PR.md", text)
    plain = ("--no-color", "--no-ext-diff", "--no-textconv")
    out = f"--output={folder / 'change.patch'}"
    _git(root, "diff", *plain, out, base_sha, head_sha)
    (folder / "suspects").mkdir()
    change = {"schema_version": 1, "repo": str(root)}
    _save(
        folder / "change.json", {**change, "base_sha": base_sha, "head_sha": head_sha}
    )
    return _unreviewed(root, base_sha, head_sha)


def _unreviewed(root: Path, base_sha: str, head_sha: str) -> list[str]:
    warnings = []
    if not network_block():
        warnings.append("tests can reach the network: no way to block it was found")
    if _git(root, "--no-optional-locks", "status", "--porcelain"):
        warnings.append("uncommitted changes; only committed work is reviewed")
    names = ("diff", "--name-only", "--no-renames", "-z", base_sha, head_sha)
    changed = _git(root, *names).split("\0")
    left_out = [
        item
        for item in DEFAULT_EXCLUDES
        if any(_excluded(path, (item,)) for path in changed if path)
    ]
    if left_out:
        folders = ", ".join(left_out)
        warnings.append(f"left out of the review though changed: {folders}")
    return warnings


def _suspects(folder: Path) -> list[Path]:
    return sorted(p for p in (folder / "suspects").iterdir() if p.is_dir())


def _usable_name(path: Path) -> bool:
    return bool(_NAME.fullmatch(path.name)) and not path.is_symlink()


def _read_suspect(path: Path) -> tuple[str, dict[str, Any]]:
    """The test and claim the reviewer wrote, or why they cannot be used."""
    if not _usable_name(path):
        raise BreakerError("suspect must be a real folder named [A-Za-z0-9._-]+")
    test = (path / "test.py").read_text(encoding="utf-8")
    claim = json.loads((path / "claim.json").read_text(encoding="utf-8"))
    if not isinstance(claim, dict):
        raise BreakerError("claim.json must hold a JSON object")
    return test, claim


def _is_proven(receipt: dict[str, Any]) -> bool:
    """A BLOCK, or a real fault in code that nothing uses yet."""
    unused = (receipt["verdict"], receipt["reason"]) == ("NOTE", "no_entry_point")
    return bool(receipt["blocking_nodes"]) and (receipt["verdict"] == "BLOCK" or unused)


def _faults(folder: Path) -> list[dict[str, Any]]:
    """Every proven fault and its state, worst first."""
    faults = []
    for path in filter(_usable_name, _suspects(folder)):
        receipt = _load(path / "receipt.json")
        if receipt is None or not _is_proven(receipt):
            continue
        recheck, answer = _load(path / "recheck.json"), _load(path / "answer.json")
        state = "answered" if answer else "open"
        if recheck and recheck["result"] == "fixed":
            state = "fixed"
        fault = dict(name=path.name, path=path, receipt=receipt, state=state)
        faults.append({**fault, "answer": answer})
    order = list(_KINDS)
    return sorted(faults, key=lambda f: order.index(f["receipt"]["kind"]))


def has_open(folder: Path) -> bool:
    return any(fault["state"] == "open" for fault in _faults(folder.resolve()))


def _replay(folder: Path, path: Path, options: dict[str, Any]) -> list[str]:
    """The ``judge`` command that repeats this suspect's verdict."""
    flags = {
        "base-tree": folder / "base",
        "head-tree": folder / "head",
        "test": path / "test.py",
        "claim": path / "claim.json",
        "pr-text": folder / "PR.md",
        **options,
    }
    command = [sys.executable, "-m", "dopemux.breaker", "judge"]
    return command + [w for k, v in flags.items() for w in (f"--{k}", str(v))]


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _prove_one(
    folder: Path, path: Path, head_digest: str, version: str, options: dict
) -> str:
    test, claim = _read_suspect(path)
    out = path / "receipt.json"
    try:
        receipt = _load(out)
    except ValueError:
        receipt = None  # unreadable, so judge again
    replay = _replay(folder, path, options)
    pr_text = (folder / "PR.md").read_text(encoding="utf-8")
    subject = {"test_sha256": _sha256(test), "claim": claim}
    now = {
        **subject,
        "head_tree_digest": head_digest,
        "pr_sha256": _sha256(pr_text),
        "python_version": version,
        "replay": shlex.join(replay),  # python path, repeats and timeout
    }
    if not receipt or any(receipt.get(key) != value for key, value in now.items()):
        verdict = judge(
            folder / "base",
            folder / "head",
            path / "test.py",
            claim,
            pr_text=pr_text,
            replay=replay,
            **options,
        )
        # An answer and a recheck speak of one test and claim, not of the settings.
        if receipt and any(receipt.get(key) != now[key] for key in subject):
            for stale in ("recheck.json", "answer.json"):
                (path / stale).unlink(missing_ok=True)
        receipt = verdict.receipt.to_dict()
        _write(out, verdict.receipt.to_json())
    if not _is_proven(receipt):
        reason = receipt["reason"]
        hint = f": {_HINTS[reason]}" if reason in _HINTS else ""
        error = _import_error(receipt)
        return f"not proven ({reason}{hint}){error and f': {error}'}"
    said = _KINDS[receipt["kind"]]
    if receipt["kind"] is None:
        refused = entry_problem(claim, folder / "head")
        said += f": entry not accepted, {refused}" if refused else ""
    return f"proven ({said})"


def _import_error(receipt: dict[str, Any]) -> str:
    """The error, when an import kept the test from running in both versions."""
    nodes = [n for side in ("head", "base") for n in receipt["runs"][side][0]["nodes"]]
    errors = [n.get("import_error") for n in nodes]
    stopped = all(n["outcome"] in ("failed", "error") for n in nodes)
    return errors[0] if stopped and all(errors) else ""


def prove(
    folder: Path,
    *,
    repeats: int = 2,
    jobs: int = 2,
    timeout: float = 120,
    python: str = sys.executable,
) -> list[str]:
    """Judge every new or changed suspect; one line for each."""
    folder = folder.resolve()
    _change(folder)
    if repeats < 2 or jobs < 1:
        raise BreakerError("--repeats must be at least 2 and --jobs at least 1")
    version = check_python(python)
    digest = tree_digest(folder / "head")
    options = dict(repeats=repeats, timeout=float(timeout), python=python)

    def one(path: Path) -> str:
        name = path.name if _NAME.fullmatch(path.name) else repr(path.name)
        try:
            return f"{name}: {_prove_one(folder, path, digest, version, options)}"
        except Exception as exc:  # one broken suspect must not stop the others
            return f"{name}: invalid: {' '.join(str(exc).split())}"

    suspects = _suspects(folder)
    if not suspects:
        raise BreakerError(f"no suspects in {folder / 'suspects'}")
    with ThreadPoolExecutor(jobs) as pool:
        lines = list(pool.map(one, suspects))
    _write_fix(folder)
    if unproven := len(suspects) - len(_faults(folder)):
        done = "" if has_open(folder) else "Nothing left to fix. "
        lines.append(f"{done}Not proven: {unproven}, see above.")
    return lines


def recheck(
    folder: Path, head: str, *, jobs: int = 2, python: str = sys.executable
) -> list[str]:
    """Run each proven fault's stored test on ``head``, fixed ones included."""
    folder = folder.resolve()
    repo = Path(_change(folder)["repo"])
    if jobs < 1:
        raise BreakerError("--jobs must be at least 1")
    check_python(python)
    sha = resolve_sha(repo, head)
    with tempfile.TemporaryDirectory() as tmp:
        tree = materialize(repo, sha, Path(tmp) / "head")

        def one(fault: dict[str, Any]) -> str:
            passed = nodes_pass(fault["receipt"], tree, python=python)
            result = "fixed" if passed else "still_broken"
            _save(fault["path"] / "recheck.json", {"head_sha": sha, "result": result})
            said = ", answered" if fault["answer"] and not passed else ""
            return f"{fault['name']}: {result}{said}"

        with ThreadPoolExecutor(jobs) as pool:
            lines = list(pool.map(one, _faults(folder)))
    _write_fix(folder)
    return lines


def answer(folder: Path, name: str, reason: str) -> None:
    """Record why a proven fault should not be fixed."""
    folder = folder.resolve()
    repo = Path(_change(folder)["repo"])
    reason = reason.strip()
    if len(reason) < MIN_REASON:
        raise BreakerError(f"--reason needs at least {MIN_REASON} characters")
    fault = next((f for f in _faults(folder) if f["name"] == name), None)
    if fault is None:
        raise BreakerError(f"not a proven fault: {name}")
    data = {"head_sha": resolve_sha(repo, "HEAD"), "reason": reason}
    _save(fault["path"] / "answer.json", data)
    _write_fix(folder)


def _line(text: object) -> str:
    return " ".join(str(text).split())


def _summary_of(fault: dict[str, Any]) -> str:
    return _line(fault["receipt"]["claim"].get("summary") or fault["name"])


def _describe(fault: dict[str, Any]) -> str:
    receipt = fault["receipt"]
    claim = receipt["claim"]
    entry = claim.get("entry")
    if receipt["kind"] is None:
        reached = _KINDS[None]
    else:
        reached = isinstance(entry, dict) and entry.get("path") or "not stated"
    lines = [
        f"## {fault['name']}",
        "",
        _summary_of(fault),
        "",
        f"- Changed file: {_line(claim.get('file') or 'not stated')}",
        f"- Reached through (says the reviewer): {_line(reached)}",
    ]
    if receipt["kind"] == "regression":
        lines.append("- Evidence: worked before this change, fails now")
    else:
        lines.append(
            "- Evidence: fails, and the reviewer says it breaks this promise: "
            f'"{_line(claim.get("quote"))}"'
        )
    if receipt["reason"].endswith("base already failed the same way"):
        lines.append("- Note: the old code failed the same way.")
    node = next(
        n
        for n in receipt["runs"]["head"][0]["nodes"]
        if n["node"] in receipt["blocking_nodes"]
    )
    failure = node.get("detail") or node["signature"]
    ticks = max(map(len, re.findall("`+", failure)), default=0)
    fence = "`" * max(3, ticks + 1)
    lines.append(f"- Test: {fault['path'] / 'test.py'}")
    lines += ["", "Failure:", "", fence, failure, fence, ""]
    lines += ["Replay:", "", f"    {receipt['replay']}", ""]
    return "\n".join(lines)


def _command(folder: Path, name: str, *args: str) -> str:
    command = [sys.executable, "-m", "dopemux.breaker", name, "--dir", str(folder)]
    return shlex.join([*command, *args])


def _write_fix(folder: Path) -> None:
    """FIX.md, for the coding agent: the open faults only."""
    faults = [f for f in _faults(folder) if f["state"] == "open"]
    if not faults:
        _write(folder / "FIX.md", "Nothing left to fix.\n")
        return
    replay = shlex.split(faults[0]["receipt"]["replay"])
    python = replay[replay.index("--python") + 1]
    extra = [] if python == sys.executable else ["--python", python]
    again = _command(folder, "recheck", "--head", "HEAD", *extra)
    refuse = _command(folder, "answer", "--suspect", "NAME", "--reason", "WHY")
    read = ""
    if any(f["receipt"]["kind"] != "regression" for f in faults):
        read = (
            "\nWhere the evidence is a promise, read the quote first; "
            "if it doesn't say that,\nanswer the fault instead of changing the code.\n"
        )
    intro = f"""# Faults to fix

1. Fix the code, not the test.
2. Keep each useful test in the project's own test suite.
3. Run the project's tests.
4. Commit.
5. Recheck: `{again}`
{read}
For a fault that should not be fixed, say why: `{refuse}`
"""
    parts = [_describe(fault) for fault in faults]
    _write(folder / "FIX.md", "\n".join([intro, *parts]))


def _not_proven(path: Path) -> str:
    """Which count an unproven suspect belongs to."""
    if _usable_name(path) and (path / "receipt.json").exists():
        return "unproven"
    try:
        _read_suspect(path)
    except (BreakerError, OSError, ValueError):
        return "invalid"
    return "waiting"


def summary(folder: Path) -> str:
    """The state of the review, for the owner."""
    folder = folder.resolve()
    head = _change(folder)["head_sha"]
    faults = _faults(folder)
    proven = {fault["name"] for fault in faults}
    rest = [_not_proven(p) for p in _suspects(folder) if p.name not in proven]
    states = [fault["state"] for fault in faults]
    counts = ", ".join(f"{s} {states.count(s)}" for s in reversed(_STATES))
    tested = len(faults) + rest.count("unproven")
    total = f"Suspicions tested {tested}, proven {len(faults)}, {counts}."
    worked = sum(fault["receipt"]["kind"] == "regression" for fault in faults)
    strength = (
        f"Worked before and broke: {worked}. "
        f"Rest on a promise as the reviewer reads it: {len(faults) - worked}."
    )
    lines = ["# Bug finder", "", total, "", strength, ""]
    for fault in sorted(faults, key=lambda f: _STATES.index(f["state"])):
        line = f"- {fault['state']}: {_summary_of(fault)}"
        if fault["state"] == "answered":
            line += f" ({_line(fault['answer']['reason'])})"
        lines.append(line)
    unproven, invalid = rest.count("unproven"), rest.count("invalid")
    # Blank lines keep these out of the last bullet when rendered.
    lines += ["", f"Not proven: {unproven}. Invalid: {invalid}."]
    if waiting := rest.count("waiting"):
        lines += ["", f"Not tested yet: {waiting}."]
    rechecks = [f["path"] / "recheck.json" for f in faults]
    if done := [path for path in rechecks if path.exists()]:
        last = _load(max(done, key=lambda p: p.stat().st_mtime_ns))["head_sha"]
        if last != head:
            lines += ["", f"Last checked at {last[:9]}."]
    return "\n".join(lines)

"""The verdict rules. Only this module can produce BLOCK."""

from __future__ import annotations

import hashlib
import shlex
import sys
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from .checks import entry_is_real, quote_is_real, reads_source_text
from .receipt import SCHEMA_VERSION, Receipt, Verdict
from .runner import (
    NodeResult,
    RunResult,
    check_python,
    import_roots,
    run_test,
    service_roots,
)
from .trees import BreakerError, tree_digest, working_copy


@dataclass(frozen=True)
class _Decision:
    verdict: str
    reason: str
    kind: str | None = None
    nodes: tuple[str, ...] = ()


def _by_node(runs: Sequence[RunResult]) -> dict[str, list[NodeResult | None]]:
    tables = [{n.node: n for n in run.nodes} for run in runs]
    names = sorted({name for table in tables for name in table})
    return {name: [table.get(name) for table in tables] for name in names}


def _outcomes(results: Sequence[NodeResult | None]) -> set[str]:
    return {r.outcome if r else "absent" for r in results}


def _third_party(node: NodeResult | None, project: set[str]) -> bool:
    return (
        node is not None
        and node.missing_module is not None
        and node.missing_module not in project
    )


def _same_import_failure(
    before: Sequence[NodeResult | None], after: Sequence[NodeResult | None]
) -> bool:
    """The import was already broken in the same way, so the change is not why."""
    seen = {(r.missing_module, r.signature) if r else None for r in [*before, *after]}
    first = next(iter(seen))
    return len(seen) == 1 and first is not None and first[0] is not None


def _place(signature: str) -> list[str]:
    """Exception type and location. A message may change from run to run."""
    return signature.split("|")[:2]


def _fails_alike(
    before: Sequence[NodeResult | None] | None, after: Sequence[NodeResult | None]
) -> bool:
    """True for a fix that did not fix, a fault that was there before, or a bad test.

    The judge cannot tell these apart, so it says so and leaves the reading to people.
    """
    if not before:
        return False
    return len({r.signature if r else None for r in [*before, *after]}) == 1


def _top_level_names(tree: Path) -> set[str]:
    return {
        child.name.removesuffix(".py")
        for root in [*import_roots(tree), *service_roots(tree)]
        for child in root.iterdir()
        if child.is_dir() or child.suffix == ".py"
    }


def _decide(
    base: Sequence[RunResult],
    head: Sequence[RunResult],
    source_text: bool,
    project: set[str],
    quoted: bool,
    entered: bool,
) -> _Decision:
    base_nodes, head_nodes = _by_node(base), _by_node(head)
    source_text = source_text or any(r.read_source for r in [*base, *head])
    # Failing to import a project module counts: head may have removed it whole.
    ran_project = any(r.ran_project for r in head) or any(
        n.missing_module in project for r in head for n in r.nodes
    )
    base_timed_out = any(r.timed_out for r in base)
    found: dict[str, list[str]] = {"regression": [], "broken_promise": []}
    notes: list[str] = []

    for name, results in head_nodes.items():
        if _outcomes(results) != {"failed"}:
            continue
        before = base_nodes.get(name, [None] * len(base))
        if len({tuple(_place(r.signature)) for r in results if r}) != 1:
            notes.append("different_signatures")
        elif any(_third_party(r, project) for r in results):
            continue  # reported below as "environment"
        elif any(r.interface_only for r in results if r):
            if _outcomes(before) == {"passed"}:
                notes.append("interface_changed")
            elif all(r and r.interface_only for r in before):
                notes.append("not_in_either_version")
            else:
                notes.append("base_not_comparable")
        elif _outcomes(before) == {"passed"}:
            found["regression"].append(name)
        elif _same_import_failure(before, results):
            notes.append("environment")
        elif _outcomes(before) <= {"failed", "error", "absent"} and not base_timed_out:
            if quoted:
                found["broken_promise"].append(name)
            else:
                notes.append("missing_quote")

    everything = [r for results in head_nodes.values() for r in results]
    outcomes = _outcomes(everything)
    broken = bool(outcomes & {"failed", "error", "timeout"})
    rule = ""
    if source_text and broken:
        rule = "source_text_assertion"
    elif any(_third_party(r, project) for r in everything):
        rule = "environment"
    elif not ran_project and "failed" in outcomes:
        rule = "never_ran_project_code"

    # A quote is weaker evidence than a before/after contrast, so it has to carry
    # one claim, and the fault has to be reachable from real code.
    promises = found["broken_promise"]
    unused: tuple[str, ...] = ()
    if len({name.split("[")[0] for name in promises}) > 1:
        notes.append("several_claims")
        promises.clear()
    elif promises and not entered:
        notes.append("no_entry_point")
        unused = tuple(promises)
        promises.clear()

    if rule in ("", "environment"):
        for kind, names in found.items():
            if names:
                reason = f"{len(names)} node(s) fail on head in every repeat"
                if any(_fails_alike(base_nodes.get(n), head_nodes[n]) for n in names):
                    reason += "; base already failed the same way"
                return _Decision("BLOCK", reason, kind, tuple(names))
    elif any(found.values()):
        return _Decision("NOTE", rule)

    for table in (base_nodes, head_nodes):
        if any(len(_outcomes(results)) > 1 for results in table.values()):
            return _Decision("FLAKY", "results differ between repeats on one tree")
    if outcomes == {"passed"}:
        return _Decision("NO_BREAK", "passes on head")
    if rule:
        return _Decision("NOTE", rule)
    if notes:
        nodes = unused if notes[0] == "no_entry_point" else ()
        return _Decision("NOTE", notes[0], nodes=nodes)
    if "timeout" in outcomes:
        return _Decision("NOTE", "timeout")
    if "error" in outcomes:
        return _Decision("NOTE", "head_error")
    if "failed" in outcomes:
        return _Decision("NOTE", "base_not_comparable")
    return _Decision("NOTE", "skipped_or_no_tests")


def judge(
    base_tree: Path,
    head_tree: Path,
    test_file: Path,
    claim: Mapping[str, Any],
    *,
    pr_text: str = "",
    repeats: int = 3,
    python: str = sys.executable,
    timeout: float = 120,
    base_sha: str | None = None,
    head_sha: str | None = None,
    replay: Sequence[str] | None = None,
) -> Verdict:
    """Run ``test_file`` on both trees and decide what it proves."""
    started = time.monotonic()
    base_tree, head_tree = Path(base_tree).resolve(), Path(head_tree).resolve()
    test_file = Path(test_file).resolve()
    if not test_file.is_file():
        raise BreakerError(f"no such test file: {test_file}")
    if repeats < 2:
        raise BreakerError("repeats must be at least 2 to detect flakiness")
    version = check_python(python)
    test_text = test_file.read_text(encoding="utf-8")

    with tempfile.TemporaryDirectory() as tmp:
        base = working_copy(base_tree, Path(tmp) / "a")
        head = working_copy(head_tree, Path(tmp) / "b")
        digests = tree_digest(base), tree_digest(head)
        project = _top_level_names(base) | _top_level_names(head)
        quoted = quote_is_real(claim, head, pr_text)
        entered = entry_is_real(claim, head)
        options: dict[str, Any] = dict(python=python, timeout=timeout, repeats=repeats)
        base_runs = run_test(base, test_file, **options)
        head_runs = run_test(head, test_file, **options)

    decision = _decide(
        base_runs, head_runs, reads_source_text(test_text), project, quoted, entered
    )
    if replay is None:  # CLAIM.json: the API takes the claim as a value
        replay = [python, "-m", "dopemux.breaker", "judge"]
        replay += ["--base-tree", str(base_tree), "--head-tree", str(head_tree)]
        replay += ["--test", str(test_file), "--claim", "CLAIM.json"]
    return Verdict(
        Receipt(
            schema_version=SCHEMA_VERSION,
            base_sha=base_sha,
            head_sha=head_sha,
            base_tree_digest=digests[0],
            head_tree_digest=digests[1],
            test_sha256=hashlib.sha256(test_text.encode()).hexdigest(),
            test_text=test_text,
            pr_sha256=hashlib.sha256(pr_text.encode()).hexdigest(),
            claim=dict(claim),
            verdict=decision.verdict,
            kind=decision.kind,
            reason=decision.reason,
            needs_reading=decision.kind == "broken_promise",
            blocking_nodes=list(decision.nodes),
            runs={
                "base": [asdict(r) for r in base_runs],
                "head": [asdict(r) for r in head_runs],
            },
            isolated=all(r.isolated for r in [*base_runs, *head_runs]),
            python_version=version,
            timeout=timeout,
            repeats=repeats,
            duration=round(time.monotonic() - started, 3),
            replay=shlex.join(replay),
        )
    )


def score_against_fix(
    receipt: Receipt | Mapping[str, Any],
    fix_tree: Path,
    *,
    python: str = sys.executable,
) -> str:
    """``confirmed`` when every blocking node passes on the fix in every repeat."""
    data = receipt.to_dict() if isinstance(receipt, Receipt) else receipt
    if data["verdict"] != "BLOCK" or not data["blocking_nodes"]:
        return "unconfirmed"
    check_python(python)
    return "confirmed" if nodes_pass(data, fix_tree, python=python) else "unconfirmed"


def nodes_pass(
    data: Mapping[str, Any], tree: Path, *, python: str = sys.executable
) -> bool:
    """Run a receipt's stored test on ``tree``: do its nodes pass in every repeat?"""
    with tempfile.TemporaryDirectory() as tmp:
        test_file = Path(tmp) / "candidate.py"
        test_file.write_text(data["test_text"], encoding="utf-8")
        copy = working_copy(Path(tree), Path(tmp) / "tree")
        runs = run_test(
            copy,
            test_file,
            python=python,
            timeout=data["timeout"],
            repeats=data["repeats"],
        )
    nodes = _by_node(runs)
    return all(
        _outcomes(nodes.get(name, [None])) == {"passed"}
        for name in data["blocking_nodes"]
    )

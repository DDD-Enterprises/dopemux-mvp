"""``python -m dopemux.breaker``: exit 0 no block, 10 BLOCK, 2 usage/environment."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Sequence

from .judge import judge, score_against_fix
from .trees import BreakerError, materialize, resolve_sha

EXIT_OK, EXIT_ERROR, EXIT_BLOCK = 0, 2, 10


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m dopemux.breaker")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("judge")
    run.add_argument("--base-tree", type=Path)
    run.add_argument("--head-tree", type=Path)
    run.add_argument("--repo", type=Path)
    run.add_argument("--base")
    run.add_argument("--head")
    run.add_argument("--test", type=Path, required=True)
    run.add_argument("--claim", type=Path, required=True)
    run.add_argument("--pr-text", type=Path)
    run.add_argument("--out", type=Path)
    run.add_argument("--python", default=sys.executable)
    run.add_argument("--repeats", type=int, default=3)
    run.add_argument("--timeout", type=float, default=120)
    score = commands.add_parser("score")
    score.add_argument("--receipt", type=Path, required=True)
    fix = score.add_mutually_exclusive_group(required=True)
    fix.add_argument("--fix-tree", type=Path)
    fix.add_argument("--fix")
    score.add_argument("--repo", type=Path, help="repository holding --fix")
    score.add_argument("--python", default=sys.executable)
    return parser


def _replay(args: argparse.Namespace, shas: dict[str, str]) -> list[str]:
    """The same judge call with absolute paths and resolved commits."""
    command = [sys.executable, "-m", "dopemux.breaker", "judge"]
    for name, value in vars(args).items():
        if name == "command" or value is None:
            continue
        value = shas.get(name, value)
        if isinstance(value, Path) or name == "python" and "/" in value:
            value = Path(value).absolute()  # keeps a venv's interpreter symlink
        command += [f"--{name.replace('_', '-')}", str(value)]
    return command


def _judge(args: argparse.Namespace) -> int:
    trees: tuple[Path, ...] = (args.base_tree, args.head_tree)
    revisions = (args.repo, args.base, args.head)
    by_tree = all(trees) and not any(revisions)
    by_repo = all(revisions) and not any(trees)
    if not (by_tree or by_repo):
        raise BreakerError("give --base-tree and --head-tree, or --repo --base --head")
    if args.out:
        out = args.out.resolve()
        for root in (args.repo, *trees):
            if root and out.is_relative_to(root.resolve()):
                raise BreakerError(f"--out must be outside the code under test: {root}")
    claim = json.loads(args.claim.read_text(encoding="utf-8"))
    if not isinstance(claim, dict):
        raise BreakerError("claim file must hold a JSON object")
    pr_text = args.pr_text.read_text(encoding="utf-8") if args.pr_text else ""
    with tempfile.TemporaryDirectory() as tmp:
        shas: dict[str, str] = {}
        if by_repo:
            shas = {
                n: resolve_sha(args.repo, getattr(args, n)) for n in ("base", "head")
            }
            trees = tuple(
                materialize(args.repo, shas[n], Path(tmp) / n) for n in ("base", "head")
            )
        verdict = judge(
            trees[0],
            trees[1],
            args.test,
            claim,
            pr_text=pr_text,
            repeats=args.repeats,
            python=args.python,
            timeout=args.timeout,
            base_sha=shas.get("base"),
            head_sha=shas.get("head"),
            replay=_replay(args, shas),
        )
    text = verdict.receipt.to_json()
    if args.out:
        args.out.write_text(text, encoding="utf-8")
        print(f"{verdict.verdict} {verdict.kind or ''} {verdict.reason}")
        for side, runs in verdict.receipt.runs.items():
            for node in runs[0]["nodes"]:
                line = f"  {side}: {node['node']} {node['outcome']}"
                print(f"{line} {node['signature']}".rstrip()[:300])
    else:
        sys.stdout.write(text)
    return EXIT_BLOCK if verdict.verdict == "BLOCK" else EXIT_OK


def _score(args: argparse.Namespace) -> int:
    receipt: dict[str, Any] = json.loads(args.receipt.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        tree = args.fix_tree
        if args.fix:
            if not args.repo:
                raise BreakerError("--fix needs --repo")
            tree = materialize(args.repo, args.fix, Path(tmp) / "fix")
        print(score_against_fix(receipt, tree, python=args.python))
    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return _judge(args) if args.command == "judge" else _score(args)
    except (BreakerError, OSError, ValueError, KeyError) as exc:
        print(f"breaker: {exc}", file=sys.stderr)
        return EXIT_ERROR

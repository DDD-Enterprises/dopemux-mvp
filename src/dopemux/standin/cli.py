"""``python -m dopemux.standin``: learn, try, replay, watch, hook, status."""

from __future__ import annotations

import argparse
import random
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Sequence

from . import guess, score, store, transcripts, watch


def learn(args: argparse.Namespace) -> int:
    folders = args.folders or [
        Path.home() / ".claude/projects",
        Path.home() / ".codex/sessions",
    ]
    counts: dict = {}
    pairs = transcripts.read(folders, counts)
    if not counts.get("files"):
        print("No session files found. The store is unchanged.")
        return 1
    store.replace("pairs.jsonl", pairs)
    questions = [p for p in pairs if p["is_question"]]
    print(f"session files: {counts.get('files', 0)}, pairs: {len(pairs)}")
    for kind, number in sorted(Counter(p["kind"] for p in pairs).items()):
        print(f"  {kind}: {number}")
    print(
        f"questions: {len(questions)}, owner-only: {sum(bool(p['owner']) for p in questions)}"
    )
    print(
        f"unreadable answers: {counts.get('unreadable', 0)}, "
        f"bad lines: {counts.get('bad lines', 0)}"
    )
    return 0


def try_one(args: argparse.Namespace) -> int:
    text = sys.stdin.read() if args.question == "-" else args.question
    asked = transcripts.said_record(text)
    past = guess.recall(asked, store.rows("pairs.jsonl"), store.now())
    out = guess.make(asked, past, args.model)
    found = out["guess"]
    if found:
        print(f"guess: {found['reply']}\nsure: {found['sure']}\nwhy: {found['why']}")
        for number in found["used"]:
            print(f"used {number}: {past[number - 1]['reply'][:200]}")
    else:
        print(f"no guess ({out['error']})")
    if out["owner"]:
        print(f"yours to answer, because {out['owner']}.")
    return 0 if found else 1


def _one(pair: dict, pairs: list[dict], model: str) -> dict:
    row = {k: pair[k] for k in ("asked", "question", "reply")}
    row.update(owner=True, sure=None, guess=None, base=None, cost=0.0)
    try:
        past = guess.recall(pair, pairs, pair["asked"])
        out = guess.make(
            pair, past, model, notes=False
        )  # today's notes may hold later rules
        found = out["guess"]
        row.update(
            owner=bool(out["owner"]),
            guessed=found,
            error=out["error"],
            cost=out["cost"],
        )
        if found:
            grades = score.grade(pair, pair["reply"], found, model)
            row.update(grades, sure=found["sure"], cost=out["cost"] + grades["cost"])
    except Exception as error:  # any failure is "no guess"
        row.update(owner=True, sure=None, error=type(error).__name__)
    return row


def replay(args: argparse.Namespace) -> int:
    pairs = store.rows("pairs.jsonl")
    since = datetime.now(timezone.utc) - timedelta(days=args.days)
    old = [
        p
        for p in pairs
        if p["is_question"] and (store.parse_time(p["asked"]) or since) > since
    ]
    chosen = random.Random(args.seed).sample(old, max(0, min(args.limit, len(old))))
    print(
        f"{len(chosen)} questions: at most {2 * len(chosen)} model calls "
        "(a guess and a judge each)."
    )
    if not args.yes:
        print("Stopped. Add --yes to make them.")
        return 1
    name = f"replay-{datetime.now(timezone.utc):%Y%m%dT%H%M%S%f}.jsonl"
    rows, stopped = [], ""
    pool = ThreadPoolExecutor(max(1, args.jobs))
    try:
        for done in as_completed(
            [pool.submit(_one, p, pairs, args.model) for p in chosen]
        ):
            rows.append(done.result())
            store.append(name, rows[-1])
    except KeyboardInterrupt:
        stopped = f", stopped early at {len(rows)} of {len(chosen)}"
    pool.shutdown(wait=not stopped, cancel_futures=True)
    print(f"replay of the last {args.days} days, seed {args.seed}{stopped}")
    print(score.report(rows))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["hook"]:  # before argparse, which would exit 2 on a surprise
        return watch.hook()
    parser = argparse.ArgumentParser(prog="python -m dopemux.standin")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("learn").add_argument("folders", nargs="*", type=Path)
    one = commands.add_parser("try")
    one.add_argument("question", help="the question, or - for stdin")
    one.add_argument("--model", default=watch.MODEL)
    many = commands.add_parser("replay")
    for name, default in (("days", 60), ("limit", 60), ("seed", 1), ("jobs", 4)):
        many.add_argument(f"--{name}", type=int, default=default)
    many.add_argument("--model", default=watch.MODEL)
    many.add_argument("--yes", action="store_true")
    toggle = commands.add_parser("watch")
    toggle.add_argument("state", choices=("on", "off"))
    toggle.add_argument("--apply", action="store_true")
    commands.add_parser("hook")
    commands.add_parser("status")
    args = parser.parse_args(argv)
    if args.command == "watch":
        return watch.switch(args.state == "on", args.apply)
    if args.command == "status":
        print(score.watch_report())
        return 0
    return {"learn": learn, "try": try_one, "replay": replay}[args.command](args)

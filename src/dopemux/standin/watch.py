"""Watch mode: the async hooks that record questions and answers, and their settings entry."""

from __future__ import annotations

import difflib
import json
import os
import shlex
import shutil
import sys
import time
from pathlib import Path

from . import guess, score, store, transcripts

MODEL = "sonnet"
OURS = "dopemux.standin hook"
EVENTS = {
    "Stop": None,
    "PreToolUse": "AskUserQuestion",
    "PostToolUse": "AskUserQuestion",
    "UserPromptSubmit": None,
}


def _event(kind: str, ident: str, **fields: object) -> None:
    store.append(
        "events.jsonl", {"type": kind, "id": ident, "time": store.now(), **fields}
    )


def _judge(ident: str) -> None:
    """Run by whichever of guess and answer arrives second; the call is already reserved."""
    item = score.watched().get(ident, {})
    asked, guessed, answered = (item.get(k) for k in ("asked", "guessed", "answered"))
    if "judged" in item or not (asked and guessed and answered):
        return
    if guessed["guess"] and answered["reply"] is not None:
        _event(
            "judged",
            ident,
            **score.grade(asked, answered["reply"], guessed["guess"], MODEL),
        )


def _guess(ident: str, record: dict, asked_at: str) -> None:
    past = guess.recall(record, store.rows("pairs.jsonl"), asked_at)
    if store.take_calls(2):  # the guess and its judge, together
        out = guess.make(record, past, MODEL)
    else:
        out = {"guess": None, "owner": "there is no guess", "error": "daily cap"}
    _event("guessed", ident, **out)
    _judge(ident)


def _ask(session: str, records: dict[str, dict]) -> None:
    """Record every question before the first guess, so that answers find them."""
    asked_at = store.now()
    for ident, record in records.items():
        _event("asked", ident, session=session, **record)
    for ident, record in records.items():
        _guess(ident, record, asked_at)


def _answer(ident: str, reply: str | None) -> None:
    _event(
        "answered", ident, reply=None if reply is None else store.scrub(reply)[:2000]
    )
    _judge(ident)


def handle(payload: dict) -> None:
    event = payload.get("hook_event_name")
    session = store.code(payload.get("session_id"))
    if event == "Stop":
        said = str(payload.get("last_assistant_message") or "")
        if transcripts.is_question(said):
            ident = store.code(session, time.time_ns())
            _ask(session, {ident: transcripts.said_record(said)})
    elif (
        event in ("PreToolUse", "PostToolUse")
        and payload.get("tool_name") == "AskUserQuestion"
    ):
        questions = (payload.get("tool_input") or {}).get("questions") or []
        tool = payload.get("tool_use_id")
        idents = [store.code(tool, q.get("question")) for q in questions]
        if event == "PreToolUse":
            path = Path(str(payload.get("transcript_path") or ""))
            said = transcripts.last_said(path) if path.is_file() else ""
            records = [transcripts.asked(q, said) for q in questions]
            _ask(session, dict(zip(idents, records)))
        else:
            given = transcripts.answers(payload.get("tool_response"), questions)
            for ident, question in zip(idents, questions):
                _answer(ident, given[str(question.get("question", ""))])
    elif event == "UserPromptSubmit":
        reply = transcripts.typed(payload, str(payload.get("prompt") or ""))
        if not reply:
            return
        mine = [
            e["id"]
            for e in store.rows("events.jsonl")
            if e.get("session") == session and e.get("type") == "asked"
        ]
        if mine and "answered" not in score.watched()[mine[-1]]:
            _answer(mine[-1], reply)


def hook() -> int:
    """Fails open: always exit 0 with nothing on stdout."""
    if os.environ.get("DOPEMUX_STANDIN_CHILD"):
        return 0
    stdout = sys.stdout
    try:
        with open(os.devnull, "w") as sys.stdout:
            handle(json.loads(sys.stdin.read()))
    except BaseException as error:  # noqa: B036 - a hook must never disturb the session
        try:
            line = store.scrub(f"{store.now()} {type(error).__name__}: {error}")[:300]
            store.write("log.txt", (line + "\n").encode())
        except Exception:
            pass
    finally:
        sys.stdout = stdout
    return 0


def command() -> str:
    source = Path(__file__).resolve().parents[2]
    return (
        f"PYTHONPATH={shlex.quote(str(source))} {shlex.quote(sys.executable)} -m {OURS} "
        "2>/dev/null || true"
    )


def changed(settings: dict, on: bool) -> dict:
    """A copy of the settings with our hooks added or removed; other hooks untouched."""
    new = json.loads(json.dumps(settings))
    hooks = new.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError("'hooks' is not an object")
    for event, matcher in EVENTS.items():
        groups = hooks.get(event, [])
        if not isinstance(groups, list) or not all(
            isinstance(g, dict) and isinstance(g.get("hooks"), list) for g in groups
        ):
            raise ValueError(f"hooks.{event} has an unexpected shape")
        mine = [
            h for g in groups for h in g["hooks"] if OURS in str(h.get("command", ""))
        ]
        entry = {"type": "command", "command": command(), "async": True, "timeout": 600}
        if on and mine == [entry]:
            continue
        kept = []
        for g in groups:
            rest = [h for h in g["hooks"] if h not in mine]
            if rest or not g["hooks"]:
                kept.append({**g, "hooks": rest})
        if on:
            kept.append({**({"matcher": matcher} if matcher else {}), "hooks": [entry]})
        if kept:
            hooks[event] = kept
        elif mine:
            del hooks[event]
    if not hooks:
        del new["hooks"]
    return new


def switch(on: bool, apply: bool) -> int:
    path = (Path.home() / ".claude/settings.json").resolve()
    try:
        old_text = path.read_text() if path.exists() else ""
        old = json.loads(old_text) if path.exists() else {}
        if not isinstance(old, dict):
            raise ValueError("not a JSON object")
        new = changed(old, on)
    except (ValueError, AttributeError) as error:
        print(f"Refusing to touch {path}: {error}")
        return 2
    if new == old:
        print("Nothing to change.")
        return 0
    text = json.dumps(new, indent=2, ensure_ascii=False) + "\n"
    before = json.dumps(old, indent=2, ensure_ascii=False) + "\n"
    print(
        "".join(
            difflib.unified_diff(
                before.splitlines(True),
                text.splitlines(True),
                str(path),
                str(path) + " (new)",
            )
        ),
        end="",
    )
    if not apply:
        print("Not written. Add --apply to write it.")
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    if old_text:
        backup = path.with_name(f"{path.name}.standin-backup-{time.time_ns()}")
        shutil.copy2(path, backup)
        print(f"Backup: {backup}")
    spare = path.with_name(f"{path.name}.standin-tmp")
    spare.write_text(text)
    spare.chmod(path.stat().st_mode if path.exists() else 0o600)
    os.replace(spare, path)
    print(f"Written: {path}")
    return 0

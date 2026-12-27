"""Read Claude Code and Codex transcripts into scrubbed (question, reply) pairs."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterator

from . import gate
from .store import code, scrub

MARKER = "[dopemux-standin-child]"
# Text the tools add in the owner's name.
WRAPPED = re.compile(
    r"<(system-reminder|local-command-\w+|command-\w+|environment_context|user_instructions|"
    r"task-notification|ide_\w+|pasted_content|INSTRUCTIONS|agent-message|cross-session-message|"
    r"bash-\w+|teammate-message|user-memory-input|subagent_notification|skill|channel|tick)"
    r"\b.*?(?:</\1>|\Z)",
    re.S,
)
NOT_TYPED = (
    "This session is being continued",
    "Caveat: The messages below",
    "[SYSTEM NOTIFICATION",
    "[Request interrupted",
    "# AGENTS.md instructions",
    "Another Claude session sent",
    "Base directory for this skill",
    "Stop hook feedback",
    "<turn_aborted",
    "[Image:",
)
REFUSED = ("The user doesn't want to proceed", "The user rejected")
NOT_PROSE = re.compile(
    r"(?s)(```|~~~).*?(\1|\Z)|`[^`\n]*`|\[[^\]\n]{0,300}\]\([^)\n]{0,600}\)|\w{1,20}://\S+"
)


def is_question(text: str) -> bool:
    """A question mark in the last paragraph, outside code and links."""
    prose = NOT_PROSE.sub(lambda m: "" if m.group(1) is None else "\n\n", text)
    paragraphs = [p for p in re.split(r"\n\s*\n", prose) if p.strip()]
    return bool(paragraphs) and "?" in paragraphs[-1]


def text_of(content: Any) -> str:
    if isinstance(content, str):
        return content
    blocks = content if isinstance(content, list) else []
    return "\n".join(
        str(b.get("text") or "")
        for b in blocks
        if isinstance(b, dict)
        and b.get("type") in ("text", "input_text", "output_text")
    )


def typed(row: dict, text: str) -> str | None:
    """The owner's own words from a user row or hook payload, else None."""
    flags = ("isMeta", "isSidechain", "isCompactSummary", "isVisibleInTranscriptOnly")
    origin = row.get("origin")
    kind = origin.get("kind") if isinstance(origin, dict) else origin
    if any(row.get(f) for f in flags) or kind not in (None, "human"):
        return None
    if row.get("promptSource") == "system":
        return None
    text = WRAPPED.sub("", text).strip()
    if text.startswith(NOT_TYPED) or text == "Tool loaded.":
        return None
    if re.fullmatch(r"/[^\s/]+", text):  # a slash command name
        return None
    return text or None


def answers(response: Any, questions: list[dict]) -> dict[str, str | None]:
    """{question: answer} from a dict with ``answers`` or from result text; None = unreadable."""
    names = [str(q.get("question", "")) for q in questions]
    given = response.get("answers") if isinstance(response, dict) else None
    if isinstance(given, dict):
        out = {}
        for name in names:
            value = given.get(name)
            value = ", ".join(map(str, value)) if isinstance(value, list) else value
            out[name] = value if isinstance(value, str) and value else None
        return out
    text = text_of(response)
    out = {}
    for name in names:
        found = re.search(
            re.escape(f'"{name}"="')
            + r'(.*?)"(?=, "|\. You can|\.?\s*$| selected | user notes)',
            text,
            re.S,
        )
        out[name] = found.group(1) if found else None
    return out


def asked(question: dict, said: str) -> dict:
    """One choice question as a record, gated on the question and its options."""
    options = [o for o in question.get("options") or [] if isinstance(o, dict)]
    name = str(question.get("question", ""))
    shown = [f"{o.get('label', '')} {o.get('description', '')}" for o in options]
    labels = [scrub(str(o.get("label", ""))) for o in options]
    return record(name, said or name, labels, gate.owner_only(name, shown))


def record(question: str, context: str, options: list[str], owner: str | None) -> dict:
    return {
        "question": scrub(question)[-1500:],
        "context": scrub(context)[-1500:],
        "options": options,
        "owner": owner,
    }


def said_record(said: str) -> dict:
    """The question is the last paragraph that asks, with anything after it."""
    parts = [p for p in re.split(r"\n\s*\n", said.strip()) if p.strip()]
    start = next(
        (i for i in reversed(range(len(parts))) if "?" in parts[i]), len(parts) - 1
    )
    question = "\n\n".join(parts[max(start, 0) :])
    return record(question, said, [], gate.owner_only(question))


def _rows(path: Path, counts: dict) -> Iterator[dict]:
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                row = json.loads(line)
            except ValueError:
                counts["bad lines"] = counts.get("bad lines", 0) + 1
                continue
            if isinstance(row, dict):
                yield row


def last_said(path: Path) -> str:
    """The agent's latest words in a transcript."""
    said = ""
    for row in _rows(path, {}):
        if row.get("type") == "assistant" and not row.get("isSidechain"):
            said = text_of((row.get("message") or {}).get("content")).strip() or said
    return said


def _pairs(path: Path, counts: dict) -> Iterator[dict]:
    said, said_at, pending, first, noticed = "", None, {}, True, False

    def pair(
        base: dict, kind: str, reply: str, at: str | None, asked_at: str | None
    ) -> dict:
        return {
            **base,
            "kind": kind,
            "reply": scrub(reply)[:2000],
            "time": at,
            "asked": asked_at,
            "session": code(path.name),
            "project": code(path.parent.name),
        }

    for row in _rows(path, counts):
        when, kind, message = row.get("timestamp"), row.get("type"), row.get("message")
        if row.get("isSidechain"):
            continue
        source = (
            (row.get("payload") or {}).get("source") if kind == "session_meta" else None
        )
        if isinstance(source, dict) and "subagent" in source:
            return
        if kind == "response_item" and isinstance(row.get("payload"), dict):  # Codex
            message = row["payload"]
            kind = message.get("role") if message.get("type") == "message" else None
        if kind not in ("user", "assistant") or not isinstance(message, dict):
            continue
        content = message.get("content")
        text = text_of(content)
        blocks = (
            [b for b in content if isinstance(b, dict)]
            if isinstance(content, list)
            else []
        )
        if kind == "assistant":
            # after a background notice, small talk does not replace an open question
            waiting = noticed and is_question(said) and not is_question(text)
            if text.strip() and not row.get("isMeta") and not waiting:
                said, said_at = text.strip(), when
            for block in blocks:
                if (
                    block.get("type") == "tool_use"
                    and block.get("name") == "AskUserQuestion"
                ):
                    questions = (block.get("input") or {}).get("questions") or []
                    pending[block.get("id")] = (questions, said, when)
            continue
        if first and text:
            first = False
            if text.startswith(MARKER):
                return
        for block in blocks:
            if block.get("type") != "tool_result":
                continue
            result = text_of(block.get("content"))
            refusal = None
            if block.get("is_error") is True and result.startswith(REFUSED):
                refusal = result.partition("the user said:")[2]
                refusal = refusal.split("\n\nNote: The user's next message")[0].strip()
                if refusal.startswith(
                    "The user wants to clarify"
                ):  # a button, not words
                    refusal = ""
            call = pending.pop(block.get("tool_use_id"), None)
            if call:
                questions, before, at = call
                if block.get("is_error") is True:
                    if not refusal:  # dismissed: the next typed message is the reply
                        continue
                    given = {str(q.get("question", "")): refusal for q in questions}
                else:
                    given = answers(row.get("toolUseResult"), questions)
                    if None in given.values():
                        given = answers(result, questions)
                for question in questions:
                    base = asked(question, before)
                    reply = given.get(str(question.get("question", "")))
                    if reply is None:
                        counts["unreadable"] = counts.get("unreadable", 0) + 1
                        continue
                    yield pair({**base, "is_question": True}, "choice", reply, when, at)
                said = ""
            elif refusal:
                base = {**said_record(said), "is_question": is_question(said)}
                yield pair(base, "refusal", refusal, when, said_at)
                said = ""
        reply = typed(row, text)
        if text and not reply:
            noticed = True
        if reply:
            noticed = False
            base = {**said_record(said), "is_question": is_question(said)}
            yield pair(
                base, "message" if said else "opening", reply, when, said_at or when
            )
            said, said_at = "", None


def read(folders: list[Path], counts: dict | None = None) -> list[dict]:
    """All pairs under the folders, oldest first; copies count once, the earliest kept."""
    counts = {} if counts is None else counts
    found = []
    for folder in folders:
        for path in sorted(Path(folder).expanduser().rglob("*.jsonl")):
            if "subagents" in path.parts or not path.is_file():  # or a dead link
                continue
            counts["files"] = counts.get("files", 0) + 1
            found += _pairs(path, counts)
    unique: dict[tuple, dict] = {}
    for pair in sorted(found, key=lambda p: str(p["time"])):
        unique.setdefault((pair["question"], pair["context"], pair["reply"]), pair)
    return list(unique.values())

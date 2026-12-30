"""The private store under ~/.dopemux/standin, and the scrubbing of what goes in it."""

from __future__ import annotations

import fcntl
import hashlib
import json
import math
import os
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

# Every repeat that can rescan is bounded: long pasted strings must stay quick.
SECRETS = [
    r"-----BEGIN [A-Z ]{0,40}PRIVATE KEY-----.*?(?:-----END [A-Z ]{0,40}PRIVATE KEY-----|\Z)",
    r"\b(?:sk|pk|rk|pa|xai|gsk|r8|hf|glpat|ghp|gho|ghu|ghs|ghr|github_pat|npm|pypi|xox[a-z]"
    r"|AKIA|ASIA|AIza|ya29|whsec|tvly|lin|dop_v1)[-_]?[A-Za-z0-9_\-.]{14,}",
    r"\beyJ[A-Za-z0-9_-]{8,2000}\.[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)?",
    r"(?i)\b(?:bearer|basic)\s+[A-Za-z0-9._~+/=-]{12,}",
    r"(?i)\b[a-z][a-z0-9+.-]{0,30}://[^\s/@:]{0,200}:[^\s/@]{1,200}@",
    r"hooks\.slack\.com/services/[\w/]+",
]
NAMED = re.compile(
    r"(?i)((?:api[_-]?key|secret|token|passw(?:or)?d|passphrase|credential|private[_-]?key|_pass)"
    r"[\w-]{0,40}[\"']?\s{0,10}(?:[:=]|\bis\b)\s{0,10}[\"']?|"
    r"--(?:password|passwd|pass|token|secret|api-?key)[ =]{1,10}[\"']?)([^\s\"',;<]{4,})"
)
EMAIL = re.compile(r"[\w.+-]{1,64}@[\w-]{1,255}(?:\.[\w-]{1,64}){1,8}")
PHONE = re.compile(r"(?<![\w.])\+?\d(?:[ ().-]{0,2}\d){8,14}(?![\w.])")
HOME = re.compile(r"(/Users|/home)/[^/\s\"'`]+")
IPADDR = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
WORD = re.compile(r"[A-Za-z0-9_+/-]{24,}={0,2}")


def _random_looking(match: re.Match) -> str:
    word = match.group(0)
    if re.fullmatch(r"[0-9a-f]{40}", word):
        return "<commit>"
    entropy = -sum(
        n / len(word) * math.log2(n / len(word)) for n in Counter(word).values()
    )
    digit = re.search(r"\d", word)
    mixed = digit and re.search(r"[A-Za-z]", word) and "/" not in word
    # An AWS secret key is about 40 characters and may hold "/".
    cases = all(re.search(kind, word) for kind in ("[a-z]", "[A-Z]", r"\d"))
    aws = 40 <= len(word) <= 44 and cases
    return "<secret>" if (mixed or aws) and entropy > 3.6 else word


def scrub(text: str) -> str:
    """Hide secrets, contact details, addresses and home folder names."""
    for pattern in SECRETS:
        text = re.sub(pattern, "<secret>", text, flags=re.S)
    text = NAMED.sub(r"\1<secret>", text)
    if "@" in text:
        text = EMAIL.sub("<email>", text)
    text = PHONE.sub("<number>", IPADDR.sub("<ip>", HOME.sub("~", text)))
    return WORD.sub(_random_looking, text)


def code(*values: object) -> str:
    return hashlib.sha256("\0".join(map(str, values)).encode()).hexdigest()[:12]


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_time(value: object) -> datetime | None:
    try:
        found = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return found if found.tzinfo else found.replace(tzinfo=timezone.utc)


def home() -> Path:
    """The store folder, made private on first use."""
    path = Path(
        os.environ.get("DOPEMUX_STANDIN_HOME") or Path.home() / ".dopemux/standin"
    )
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.chmod(0o700)
    return path


def _open(name: str, flags: int) -> int:
    handle = os.open(home() / name, flags | os.O_CREAT, 0o600)
    os.fchmod(handle, 0o600)
    return handle


def _lines(rows: Iterable[dict]) -> bytes:
    return "".join(json.dumps(row) + "\n" for row in rows).encode()


def write(name: str, data: bytes) -> None:
    """One append, one write call: parallel sessions cannot interleave lines."""
    handle = _open(name, os.O_WRONLY | os.O_APPEND)
    try:
        os.write(handle, data)
    finally:
        os.close(handle)


def append(name: str, row: dict) -> None:
    write(name, _lines([row]))


def replace(name: str, rows: Iterable[dict]) -> None:
    """Rewrite a file atomically."""
    spare = f"{name}.{os.getpid()}.tmp"
    with os.fdopen(_open(spare, os.O_WRONLY | os.O_TRUNC), "wb") as out:
        out.write(_lines(rows))
    os.replace(home() / spare, home() / name)


def rows(name: str) -> list[dict[str, Any]]:
    """Every readable line; a torn or foreign line is skipped."""
    found = []
    try:
        with open(home() / name, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                try:
                    found.append(json.loads(line))
                except ValueError:
                    continue
    except FileNotFoundError:
        pass
    return [row for row in found if isinstance(row, dict)]


def take_calls(wanted: int) -> bool:
    """Reserve watch-mode model calls under today's cap; False when they do not fit."""
    cap = int(os.environ.get("DOPEMUX_STANDIN_DAILY") or 100)
    with os.fdopen(_open("cap.lock", os.O_RDWR), "r+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        today = now()[:10]
        day, _, used = lock.read().partition(" ")
        count = (int(used) if day == today else 0) + wanted
        if count > cap:
            return False
        lock.seek(0)
        lock.truncate()
        lock.write(f"{today} {count}")
    append("events.jsonl", {"type": "call", "time": now()})
    return True

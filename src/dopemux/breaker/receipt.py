"""The judge's output types."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Any

SCHEMA_VERSION = 1


@dataclass(frozen=True)
class Receipt:
    schema_version: int
    base_sha: str | None
    head_sha: str | None
    base_tree_digest: str
    head_tree_digest: str
    test_sha256: str
    test_text: str
    pr_sha256: str
    claim: dict[str, Any]
    verdict: str  # BLOCK | NOTE | FLAKY | NO_BREAK
    kind: str | None  # regression | broken_promise
    reason: str
    needs_reading: bool
    blocking_nodes: list[str]  # nodes that fail in every head run
    runs: dict[str, list[dict[str, Any]]]
    isolated: bool
    python_version: str
    timeout: float
    repeats: int
    duration: float
    replay: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n"


@dataclass(frozen=True)
class Verdict:
    receipt: Receipt

    @property
    def verdict(self) -> str:
        return self.receipt.verdict

    @property
    def kind(self) -> str | None:
        return self.receipt.kind

    @property
    def reason(self) -> str:
        return self.receipt.reason

    @property
    def needs_reading(self) -> bool:
        return self.receipt.needs_reading

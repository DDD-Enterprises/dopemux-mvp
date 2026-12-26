"""Schema, differential, and acceptance tests for TP-DMX-EMBEDDED-AUDIT-AGY-GEMINI4-001.

Verifies admission of the 13 Gate-3A-cleared AGY embedded-audit selectors
(9 Gemini 4 / orchestrator + 4 Claude 5.5 on AGY) into
``schemas/proof/embedded_audit.schema.json`` while preserving full backward
compatibility with all pre-change tool/model pairs and rejecting retired
selectors (``gemini-4-argon-*``, ``gemini-3.8-flash-*``, ``gpt-oss-120b-*``,
``-low`` variants, and ``gemini-4-hydrogen-medium``).
"""

from __future__ import annotations

import copy
import hashlib
import itertools
import json
from pathlib import Path
import subprocess
from typing import Any

from jsonschema import Draft7Validator
import pytest

from scripts.audit.agy_audit_runner import AGY_CLEARED_AUDIT_MODELS
from scripts.audit.local_audit_acceptance import schema_validation_errors

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = REPO_ROOT / "schemas" / "proof" / "embedded_audit.schema.json"
PRE_CHANGE_SCHEMA_PATH = (
    REPO_ROOT
    / "tests"
    / "audit"
    / "fixtures"
    / "embedded_audit.schema.pre_agy_gemini4.json"
)
PRE_CHANGE_REF = "041934957233427fb9b94dfbcd6dc798f069401d"
PRE_CHANGE_SCHEMA_SHA256 = (
    "e8308d83d0930e440f0e6df9af583cd1a57ee176864f5621f2448f7b2d348103"
)

ADMITTED_AGY_GEMINI4_MODELS: tuple[str, ...] = (
    "gemini-4-neon-medium",
    "gemini-4-neon-high",
    "gemini-4-neon-xhigh",
    "gemini-4-carbon-medium",
    "gemini-4-carbon-high",
    "gemini-4-hydrogen-high",
    "gemini-4-hydrogen-xhigh",
    "gemini-pro-orchestrator",
    "gemini-pro-orchestrator-neon",
    "claude-sonnet-5-5-medium",
    "claude-sonnet-5-5-high",
    "claude-opus-5-5-medium",
    "claude-opus-5-5-high",
)

RETIRED_OR_EXCLUDED_AGY_MODELS: tuple[str, ...] = (
    "gemini-4-argon-low",
    "gemini-4-argon-medium",
    "gemini-4-argon-high",
    "gemini-3.8-flash-low",
    "gemini-3.8-flash-medium",
    "gemini-3.8-flash-high",
    "gemini-pro-orchestrator-argon",
    "gpt-oss-120b-medium",
    "gemini-4-neon-low",
    "gemini-4-carbon-low",
    "gemini-4-hydrogen-low",
    "gemini-4-hydrogen-medium",
    "claude-sonnet-5-5-low",
    "claude-opus-5-5-low",
)

NON_AGY_TOOLS: tuple[str, ...] = (
    "antigravity",
    "claude-code-cli",
    "copilot-cli",
    "gemini-cli",
    "grok-cli",
    "opencode-cli",
    "pal-mcp-clink",
    "none",
)

PRE_CHANGE_TOOLS: tuple[str, ...] = (
    "agy",
    "antigravity",
    "claude-code-cli",
    "copilot-cli",
    "gemini-cli",
    "grok-cli",
    "opencode-cli",
    "pal-mcp-clink",
    "none",
)

PRE_CHANGE_MODELS: tuple[str, ...] = (
    "sonnet",
    "claude-sonnet-4.6",
    "opus",
    "gemini",
    "gemini-3.1-pro-high",
    "grok-4.5",
    "grok-4.7",
    "kimi-k3",
    "unknown",
)


def _schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _audit(
    *,
    auditor_tool: str = "agy",
    auditor_model: str = "gemini-4-neon-high",
    status: str = "PASS",
    **overrides: Any,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "required": True,
        "status": status,
        "auditor_tool": auditor_tool,
        "auditor_model": auditor_model,
        "invocation": (
            f"agy --model {auditor_model} --sandbox --disable-slash-commands "
            "--settings '<sealed-deny-all>' --input-format stream-json "
            "--output-format stream-json --print-timeout 900s"
        ),
        "exit_code": 0,
        "report_path": "proof/TP-DMX-EMBEDDED-AUDIT-AGY-GEMINI4-001/AUDITOR_REPORT.md",
        "findings": [],
        "fixes_applied": [],
        "remaining_risks": [],
        "skip_reason": None,
    }
    payload.update(overrides)
    return payload


def _errors(audit: dict[str, Any]) -> list[Any]:
    return list(Draft7Validator(_schema()).iter_errors(audit))


def test_cleared_models_constant_matches_schema_admission() -> None:
    assert tuple(AGY_CLEARED_AUDIT_MODELS.keys()) == ADMITTED_AGY_GEMINI4_MODELS
    assert len(ADMITTED_AGY_GEMINI4_MODELS) == 13


@pytest.mark.parametrize("model", ADMITTED_AGY_GEMINI4_MODELS)
def test_every_admitted_agy_model_passes_with_agy_tool(model: str) -> None:
    audit = _audit(auditor_tool="agy", auditor_model=model)
    assert _errors(audit) == []
    assert schema_validation_errors(audit, _schema()) == []


@pytest.mark.parametrize(
    ("tool", "model"),
    list(itertools.product(NON_AGY_TOOLS, ADMITTED_AGY_GEMINI4_MODELS)),
)
def test_admitted_agy_models_rejected_for_non_agy_tools(tool: str, model: str) -> None:
    audit = _audit(auditor_tool=tool, auditor_model=model)
    assert _errors(audit)
    assert schema_validation_errors(audit, _schema())


@pytest.mark.parametrize("bad_model", RETIRED_OR_EXCLUDED_AGY_MODELS)
def test_retired_or_excluded_agy_models_rejected(bad_model: str) -> None:
    audit = _audit(auditor_tool="agy", auditor_model=bad_model)
    assert _errors(audit)
    assert schema_validation_errors(audit, _schema())


def test_pre_change_fixture_hash_pin_and_delta() -> None:
    actual_sha = hashlib.sha256(PRE_CHANGE_SCHEMA_PATH.read_bytes()).hexdigest()
    assert actual_sha == PRE_CHANGE_SCHEMA_SHA256

    old = json.loads(PRE_CHANGE_SCHEMA_PATH.read_text(encoding="utf-8"))
    new = _schema()

    assert (
        new["properties"]["auditor_tool"]["enum"]
        == old["properties"]["auditor_tool"]["enum"]
    )
    old_models = old["properties"]["auditor_model"]["enum"]
    new_models = new["properties"]["auditor_model"]["enum"]
    assert sorted(new_models) == sorted(old_models + list(ADMITTED_AGY_GEMINI4_MODELS))

    def _rest(schema: dict[str, Any]) -> dict[str, Any]:
        rest = copy.deepcopy(schema)
        del rest["allOf"]
        del rest["properties"]["auditor_model"]["enum"]
        return rest

    assert _rest(new) == _rest(old)
    assert new["allOf"][:-1] == old["allOf"]
    assert len(new["allOf"]) == len(old["allOf"]) + 1

    added = new["allOf"][-1]
    assert added["if"]["properties"]["auditor_model"] == {
        "enum": list(ADMITTED_AGY_GEMINI4_MODELS)
    }
    assert added["if"]["required"] == ["auditor_model"]
    assert added["then"]["properties"]["auditor_tool"] == {"const": "agy"}
    assert added["then"]["required"] == ["auditor_tool"]


def test_vendored_pre_change_schema_matches_git_ref_when_available() -> None:
    try:
        proc = subprocess.run(
            ["git", "show", f"{PRE_CHANGE_REF}:schemas/proof/embedded_audit.schema.json"],
            cwd=REPO_ROOT,
            capture_output=True,
            check=False,
        )
    except OSError:
        pytest.skip("git binary unavailable")
    if proc.returncode != 0:
        pytest.skip(f"git ref {PRE_CHANGE_REF} unavailable in shallow checkout")
    assert proc.stdout == PRE_CHANGE_SCHEMA_PATH.read_bytes()


def test_backward_compatibility_pre_change_valid_pairs_stay_valid() -> None:
    """Nothing valid under the pre-change schema became invalid."""
    old_validator = Draft7Validator(
        json.loads(PRE_CHANGE_SCHEMA_PATH.read_text(encoding="utf-8"))
    )
    new_validator = Draft7Validator(_schema())
    for tool, model in itertools.product(PRE_CHANGE_TOOLS, PRE_CHANGE_MODELS):
        sample = _audit(auditor_tool=tool, auditor_model=model)
        if not list(old_validator.iter_errors(sample)):
            assert list(new_validator.iter_errors(sample)) == [], (
                f"Previously valid pair ({tool}, {model}) regressed"
            )

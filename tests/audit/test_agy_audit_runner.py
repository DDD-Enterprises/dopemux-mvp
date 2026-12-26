"""Hermetic unit tests for scripts/audit/agy_audit_runner.py."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess

import pytest

from scripts.audit.agy_audit_runner import (
    AGY_CANDIDATE_AUDIT_MODELS,
    SEALED_PERMISSION_DENIES,
    build_agy_audit_argv,
    build_sealed_agy_settings,
    build_stream_json_stdin,
    parse_agy_stream_json,
    run_sealed_agy_audit,
    validate_agy_model_selector,
)


def _ndjson(events: list[dict]) -> bytes:
    return ("\n".join(json.dumps(ev) for ev in events) + "\n").encode("utf-8")


def _valid_response_json(*, verdict: str = "PASS") -> str:
    return json.dumps(
        {
            "status": "ok",
            "verdict": verdict,
            "findings": [],
            "risks": ["Static diff audit only; validation_status=NOT_RUN."],
            "rationale": "Inspected all changed files and verified invariants fail closed.",
            "inspected_paths": ["services/example.py"],
            "evidence_refs": ["services/example.py:10-20"],
            "validation_status": "NOT_RUN",
        }
    )


def test_build_sealed_agy_settings_denies_all_tools_and_pins_orchestrator() -> None:
    neon = build_sealed_agy_settings("gemini-4-neon-high")
    assert neon["allowNonWorkspaceAccess"] is False
    assert neon["toolPermission"] == "request-review"
    assert neon["permissions"]["allow"] == []
    assert tuple(neon["permissions"]["deny"]) == SEALED_PERMISSION_DENIES
    assert "orchestrator" not in neon

    orch = build_sealed_agy_settings("gemini-pro-orchestrator")
    assert orch["orchestrator"] == {"planner": "Gemini 4 Carbon (High)"}

    orch_neon = build_sealed_agy_settings("gemini-pro-orchestrator-neon")
    assert orch_neon["orchestrator"] == {"planner": "Gemini 4 Neon (High)"}


@pytest.mark.parametrize(
    "bad_model",
    [
        "gemini-4-argon-high",
        "gemini-4-argon-medium",
        "gemini-3.8-flash-medium",
        "gemini-3.8-flash-low",
        "gemini-3.1-pro-high",
        "gemini-pro-orchestrator-argon",
        "gpt-oss-120b-medium",
        "gemini-4-hydrogen-low",
        "gemini-4-hydrogen-medium",
        "unknown-model",
        "",
    ],
)
def test_retired_and_unadmitted_selectors_fail_closed(bad_model: str) -> None:
    with pytest.raises(ValueError):
        validate_agy_model_selector(bad_model)
    with pytest.raises(ValueError):
        build_sealed_agy_settings(bad_model)


def test_stream_json_stdin_avoids_argv_truncation_for_large_prompts() -> None:
    large_prompt = "A" * 250_000
    argv, display = build_agy_audit_argv("gemini-4-carbon-high", timeout_seconds=120)
    assert "-p" not in argv
    assert "--print" not in argv
    assert "--input-format" in argv and "stream-json" in argv
    assert "--output-format" in argv and "stream-json" in argv
    assert "--sandbox" in argv
    assert "--disable-slash-commands" in argv
    assert "<sealed-deny-all>" in display

    stdin_bytes = build_stream_json_stdin(large_prompt)
    frame = json.loads(stdin_bytes.decode("utf-8"))
    assert frame == {"event": "user", "message": {"content": large_prompt}}


def test_run_sealed_agy_audit_parses_clean_stream_and_preserves_model() -> None:
    captured: dict = {}

    def fake_run(argv, **kwargs):
        captured["argv"] = argv
        captured["cwd"] = kwargs["cwd"]
        captured["input"] = kwargs["input"]
        assert Path(kwargs["cwd"]).exists()
        assert list(Path(kwargs["cwd"]).iterdir()) == []
        stdout = _ndjson(
            [
                {
                    "event": "init",
                    "conversation_id": "conv-123",
                    "init": {
                        "cwd": kwargs["cwd"],
                        "tools": [],
                        "permission_mode": "request-review",
                        "model": "gemini-4-neon-high",
                    },
                },
                {
                    "event": "step_update",
                    "step_update": {
                        "conversation_id": "conv-123",
                        "step_index": 0,
                        "state": "DONE",
                        "step_type": "user_input",
                    },
                },
                {
                    "event": "step_update",
                    "step_update": {
                        "conversation_id": "conv-123",
                        "step_index": 1,
                        "state": "DONE",
                        "step_type": "system_message",
                    },
                },
                {
                    "event": "step_update",
                    "step_update": {
                        "conversation_id": "conv-123",
                        "step_index": 2,
                        "state": "DONE",
                        "step_type": "agent_response",
                        "text_delta": _valid_response_json(),
                    },
                },
                {
                    "event": "result",
                    "result": {
                        "conversation_id": "conv-123",
                        "status": "SUCCESS",
                        "response": _valid_response_json(),
                        "duration_seconds": 3.2,
                        "num_turns": 1,
                        "usage": {"total_tokens": 500},
                    },
                },
            ]
        )
        return subprocess.CompletedProcess(argv, 0, stdout=stdout, stderr=b"")

    res = run_sealed_agy_audit(
        "gemini-4-neon-high",
        "Audit this diff",
        report_path="proof/TP-TEST/AUDITOR_REPORT.md",
        subprocess_run=fake_run,
        which_fn=lambda name: "/usr/local/bin/agy" if name == "agy" else None,
    )

    assert res.exit_code == 0
    assert res.stream.conversation_id == "conv-123"
    assert res.stream.containment_violated is False
    assert res.embedded_audit["auditor_tool"] == "agy"
    assert res.embedded_audit["auditor_model"] == "gemini-4-neon-high"
    assert res.embedded_audit["status"] == "PASS_WITH_RISKS"


def test_run_sealed_agy_audit_fails_closed_on_tool_or_subagent_step() -> None:
    def fake_run(argv, **kwargs):
        stdout = _ndjson(
            [
                {
                    "event": "init",
                    "conversation_id": "conv-tool",
                    "init": {"permission_mode": "request-review"},
                },
                {
                    "event": "step_update",
                    "step_update": {
                        "conversation_id": "conv-tool",
                        "step_index": 1,
                        "state": "DONE",
                        "step_type": "tool",
                        "tool_name": "run_command",
                    },
                },
                {
                    "event": "result",
                    "result": {
                        "conversation_id": "conv-tool",
                        "status": "SUCCESS",
                        "num_turns": 1,
                        "response": _valid_response_json(),
                    },
                },
            ]
        )
        return subprocess.CompletedProcess(argv, 0, stdout=stdout, stderr=b"")

    res = run_sealed_agy_audit(
        "gemini-4-carbon-high",
        "Audit this diff",
        report_path="proof/TP-TEST/AUDITOR_REPORT.md",
        subprocess_run=fake_run,
        which_fn=lambda name: "/usr/local/bin/agy",
    )

    assert res.stream.containment_violated is True
    assert res.embedded_audit["status"] == "NEEDS_SUPERVISOR"
    assert any("containment violated" in r.lower() for r in res.embedded_audit["remaining_risks"])


def test_run_sealed_agy_audit_rejects_prose_and_normalizes_critical_findings() -> None:
    def fake_prose(argv, **kwargs):
        stdout = _ndjson(
            [
                {"event": "init", "conversation_id": "conv-prose", "init": {}},
                {
                    "event": "result",
                    "result": {
                        "conversation_id": "conv-prose",
                        "status": "SUCCESS",
                        "num_turns": 1,
                        "response": "Looks good! PASS",
                    },
                },
            ]
        )
        return subprocess.CompletedProcess(argv, 0, stdout=stdout, stderr=b"")

    prose_res = run_sealed_agy_audit(
        "claude-sonnet-5-5-medium",
        "Audit this diff",
        report_path="proof/TP-TEST/AUDITOR_REPORT.md",
        subprocess_run=fake_prose,
        which_fn=lambda name: "/usr/local/bin/agy",
    )
    assert prose_res.embedded_audit["status"] == "NEEDS_SUPERVISOR"

    crit_payload = json.dumps(
        {
            "status": "ok",
            "verdict": "FAIL",
            "findings": [
                {
                    "id": "F1",
                    "severity": "critical",
                    "title": "Auth bypass",
                    "status": "open",
                    "body": "Empty secret accepted.",
                }
            ],
            "risks": [],
            "rationale": "Critical auth bypass found.",
            "inspected_paths": ["a.py"],
            "evidence_refs": ["a.py:1"],
            "validation_status": "NOT_RUN",
        }
    )

    def fake_crit(argv, **kwargs):
        stdout = _ndjson(
            [
                {"event": "init", "conversation_id": "conv-crit", "init": {}},
                {
                    "event": "result",
                    "result": {
                        "conversation_id": "conv-crit",
                        "status": "SUCCESS",
                        "num_turns": 1,
                        "response": f"```json\n{crit_payload}\n```",
                    },
                },
            ]
        )
        return subprocess.CompletedProcess(argv, 0, stdout=stdout, stderr=b"")

    crit_res = run_sealed_agy_audit(
        "claude-opus-5-5-high",
        "Audit this diff",
        report_path="proof/TP-TEST/AUDITOR_REPORT.md",
        subprocess_run=fake_crit,
        which_fn=lambda name: "/usr/local/bin/agy",
    )
    assert crit_res.embedded_audit["status"] == "FAIL"
    assert crit_res.embedded_audit["findings"][0]["severity"] == "BLOCKING"
    assert crit_res.embedded_audit["findings"][0]["status"] == "OPEN"
    assert len(AGY_CANDIDATE_AUDIT_MODELS) == 13


def test_run_sealed_agy_audit_fails_closed_on_print_timeout_with_zero_exit() -> None:
    def fake_timeout(argv, **kwargs):
        stdout = _ndjson(
            [
                {"event": "init", "conversation_id": "conv-to", "init": {}},
                {
                    "event": "result",
                    "result": {
                        "conversation_id": "conv-to",
                        "status": "SUCCESS",
                        "response": "",
                        "duration_seconds": 0,
                        "num_turns": 0,
                        "finished_reason": "print_timeout",
                    },
                },
            ]
        )
        return subprocess.CompletedProcess(argv, 0, stdout=stdout, stderr=b"")

    res = run_sealed_agy_audit(
        "gemini-4-hydrogen-high",
        "Audit this diff",
        report_path="proof/TP-TEST/AUDITOR_REPORT.md",
        subprocess_run=fake_timeout,
        which_fn=lambda name: "/usr/local/bin/agy",
    )
    assert res.stream.finished_reason == "print_timeout"
    assert res.stream.num_turns == 0
    assert res.embedded_audit["status"] == "NEEDS_SUPERVISOR"
    assert any("did not complete a turn" in r for r in res.embedded_audit["remaining_risks"])


def test_normalize_verdict_findings_parses_string_and_dict_aliases() -> None:
    payload = json.dumps(
        {
            "status": "ok",
            "verdict": "FAIL",
            "findings": [
                "CRITICAL (services/gateway/token_verifier.py): fail-open on empty expected_secret",
                "[HIGH] Path traversal via tenant_id",
                "NOTE: static diff inspection only",
                {
                    "severity": "high",
                    "summary": "Missing root containment",
                    "detail": "tenant_id is joined directly",
                    "evidence": "token_verifier.py:22",
                },
                {
                    "severity": "critical",
                    "issue": "verify_bearer_token returns True on empty expected_secret",
                    "path": "services/gateway/token_verifier.py",
                    "lines": "11-14",
                },
            ],
            "risks": [],
            "rationale": "Multiple defects detected.",
            "inspected_paths": ["services/gateway/token_verifier.py"],
            "evidence_refs": ["services/gateway/token_verifier.py:1-26"],
            "validation_status": "NOT_RUN",
        }
    )

    def fake_strings(argv, **kwargs):
        stdout = _ndjson(
            [
                {"event": "init", "conversation_id": "conv-str", "init": {}},
                {
                    "event": "result",
                    "result": {
                        "conversation_id": "conv-str",
                        "status": "SUCCESS",
                        "num_turns": 1,
                        "response": payload,
                    },
                },
            ]
        )
        return subprocess.CompletedProcess(argv, 0, stdout=stdout, stderr=b"")

    res = run_sealed_agy_audit(
        "gemini-4-carbon-high",
        "Audit this diff",
        report_path="proof/TP-TEST/AUDITOR_REPORT.md",
        subprocess_run=fake_strings,
        which_fn=lambda name: "/usr/local/bin/agy",
    )
    findings = res.embedded_audit["findings"]
    assert [f["severity"] for f in findings] == ["BLOCKING", "HIGH", "INFO", "HIGH", "BLOCKING"]
    assert findings[0]["title"].startswith("(services/gateway/token_verifier.py)")
    assert findings[1]["title"] == "Path traversal via tenant_id"
    assert findings[3]["title"] == "Missing root containment"
    assert "evidence: token_verifier.py:22" in findings[3]["body"]
    assert set(findings[3].keys()) == {"id", "severity", "title", "status", "body"}
    assert findings[4]["title"] == "verify_bearer_token returns True on empty expected_secret"
    assert "services/gateway/token_verifier.py:11-14" in findings[4]["body"]
    assert "verify_bearer_token returns True" in findings[4]["body"]
    assert set(findings[4].keys()) == {"id", "severity", "title", "status", "body"}

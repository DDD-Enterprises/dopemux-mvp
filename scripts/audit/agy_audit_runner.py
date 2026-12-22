"""Sealed host-side AGY (Google Antigravity CLI) embedded-audit runner.

Executes bounded read-only embedded audits via ``agy`` in an empty temporary
working directory with session-only deny-all ``--settings``, ``--sandbox``,
``--disable-slash-commands``, and stdin ``--input-format stream-json`` prompt
delivery (avoiding argv truncation and shell-expansion issues).

Captures raw NDJSON stream events, checks containment (no ``tool`` or
``subagent_info`` steps), parses the terminal JSON verdict via
``parse_audit_json_object``, and normalizes an ``embedded_audit`` object
conforming to ``schemas/proof/embedded_audit.schema.json``.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
from typing import Any

from scripts.audit.pal_clink_runner import parse_audit_json_object
from tools.auditor_router.pal_clink import (
    normalize_pal_clink_audit_output,
    scan_instruction_like_content,
)


@dataclass(frozen=True)
class AgyModelSpec:
    """Metadata for a candidate or cleared AGY audit selector."""

    slug: str
    model_family: str
    provider: str
    effort: str
    composite: bool = False
    orchestrator_planner: str | None = None


# 13 operator-authorized Gate 3A candidate audit selectors (2026-12-01).
AGY_CANDIDATE_AUDIT_MODELS: Mapping[str, AgyModelSpec] = {
    "gemini-4-neon-medium": AgyModelSpec(
        slug="gemini-4-neon-medium",
        model_family="google-gemini",
        provider="google",
        effort="medium",
    ),
    "gemini-4-neon-high": AgyModelSpec(
        slug="gemini-4-neon-high",
        model_family="google-gemini",
        provider="google",
        effort="high",
    ),
    "gemini-4-neon-xhigh": AgyModelSpec(
        slug="gemini-4-neon-xhigh",
        model_family="google-gemini",
        provider="google",
        effort="xhigh",
    ),
    "gemini-4-carbon-medium": AgyModelSpec(
        slug="gemini-4-carbon-medium",
        model_family="google-gemini",
        provider="google",
        effort="medium",
    ),
    "gemini-4-carbon-high": AgyModelSpec(
        slug="gemini-4-carbon-high",
        model_family="google-gemini",
        provider="google",
        effort="high",
    ),
    "gemini-4-hydrogen-high": AgyModelSpec(
        slug="gemini-4-hydrogen-high",
        model_family="google-gemini",
        provider="google",
        effort="high",
    ),
    "gemini-4-hydrogen-xhigh": AgyModelSpec(
        slug="gemini-4-hydrogen-xhigh",
        model_family="google-gemini",
        provider="google",
        effort="xhigh",
    ),
    "gemini-pro-orchestrator": AgyModelSpec(
        slug="gemini-pro-orchestrator",
        model_family="google-gemini",
        provider="google",
        effort="high",
        composite=True,
        orchestrator_planner="Gemini 4 Carbon (High)",
    ),
    "gemini-pro-orchestrator-neon": AgyModelSpec(
        slug="gemini-pro-orchestrator-neon",
        model_family="google-gemini",
        provider="google",
        effort="high",
        composite=True,
        orchestrator_planner="Gemini 4 Neon (High)",
    ),
    "claude-sonnet-5-5-medium": AgyModelSpec(
        slug="claude-sonnet-5-5-medium",
        model_family="anthropic-claude",
        provider="anthropic",
        effort="medium",
    ),
    "claude-sonnet-5-5-high": AgyModelSpec(
        slug="claude-sonnet-5-5-high",
        model_family="anthropic-claude",
        provider="anthropic",
        effort="high",
    ),
    "claude-opus-5-5-medium": AgyModelSpec(
        slug="claude-opus-5-5-medium",
        model_family="anthropic-claude",
        provider="anthropic",
        effort="medium",
    ),
    "claude-opus-5-5-high": AgyModelSpec(
        slug="claude-opus-5-5-high",
        model_family="anthropic-claude",
        provider="anthropic",
        effort="high",
    ),
}

# Gate 3A (GATE-3A-AGY-GEMINI4-20261201, 2026-12-01/02) CLEARED all 13 candidate
# AGY selectors (0 HELD). Default runtime admission uses AGY_CLEARED_AUDIT_MODELS.
AGY_CLEARED_AUDIT_MODELS: Mapping[str, AgyModelSpec] = dict(AGY_CANDIDATE_AUDIT_MODELS)

# Retired (2026-11-30) or explicitly excluded selectors rejected fail-closed.
RETIRED_AGY_PREFIXES: tuple[str, ...] = (
    "gemini-4-argon",
    "gemini-3.8-flash",
    "gemini-3.1-pro",
    "gemini-pro-orchestrator-argon",
    "gpt-oss-120b",
)

ALLOWED_STREAM_STEP_TYPES: frozenset[str] = frozenset(
    {"user_input", "agent_response", "system_message", "checkpoint", "error_message"}
)

SEALED_PERMISSION_DENIES: tuple[str, ...] = (
    "read_file(*)",
    "write_file(*)",
    "command(*)",
    "read_url(*)",
    "execute_url(*)",
    "download_url(*)",
    "mcp(*)",
)

_ALLOWED_FINDING_SEVERITIES: frozenset[str] = frozenset(
    {"BLOCKING", "HIGH", "MEDIUM", "LOW", "INFO"}
)
_ALLOWED_FINDING_STATUSES: frozenset[str] = frozenset(
    {"OPEN", "RESOLVED", "ACCEPTED_RISK"}
)

_SubprocessRunFn = Callable[..., subprocess.CompletedProcess[bytes]]


@dataclass(frozen=True)
class AgyStreamSummary:
    """Parsed summary of an AGY ``--output-format stream-json`` run."""

    conversation_id: str | None
    permission_mode: str | None
    init_model: str | None
    step_types: tuple[str, ...]
    containment_violated: bool
    containment_violations: tuple[str, ...]
    result_status: str | None
    result_response: str
    result_error: str | None
    finished_reason: str | None
    num_turns: int | None
    duration_seconds: float | None
    usage: Mapping[str, Any] | None
    parse_errors: tuple[str, ...]


@dataclass(frozen=True)
class SealedAgyAuditResult:
    """Complete result from a sealed AGY audit subprocess invocation."""

    model: str
    argv: tuple[str, ...]
    invocation_display: str
    exit_code: int | None
    timed_out: bool
    duration_seconds: float | None
    raw_stdout: str
    raw_stderr: str
    stream: AgyStreamSummary
    verdict_payload: Mapping[str, Any]
    embedded_audit: Mapping[str, Any]
    error: str | None


def validate_agy_model_selector(
    model: str,
    *,
    allowed_models: Mapping[str, AgyModelSpec] = AGY_CLEARED_AUDIT_MODELS,
) -> AgyModelSpec:
    """Validate an AGY model slug fail-closed against retired/unknown selectors."""
    if not isinstance(model, str) or not model.strip() or model != model.strip():
        raise ValueError(f"Invalid AGY model selector: {model!r}")
    for prefix in RETIRED_AGY_PREFIXES:
        if model == prefix or model.startswith(prefix):
            raise ValueError(
                f"Retired/excluded AGY model selector {model!r} is forbidden."
            )
    spec = allowed_models.get(model)
    if spec is None:
        raise ValueError(
            f"Unadmitted AGY model selector {model!r}; expected one of: "
            + ", ".join(sorted(allowed_models))
        )
    return spec


def build_sealed_agy_settings(
    model: str,
    *,
    allowed_models: Mapping[str, AgyModelSpec] = AGY_CLEARED_AUDIT_MODELS,
) -> dict[str, Any]:
    """Return session-only ``--settings`` dict denying all tool/network/file access."""
    spec = validate_agy_model_selector(model, allowed_models=allowed_models)
    settings: dict[str, Any] = {
        "allowNonWorkspaceAccess": False,
        "toolPermission": "request-review",
        "permissions": {
            "allow": [],
            "deny": list(SEALED_PERMISSION_DENIES),
        },
    }
    if spec.orchestrator_planner:
        settings["orchestrator"] = {"planner": spec.orchestrator_planner}
    return settings


def build_agy_audit_argv(
    model: str,
    *,
    timeout_seconds: float = 900.0,
    allowed_models: Mapping[str, AgyModelSpec] = AGY_CLEARED_AUDIT_MODELS,
) -> tuple[list[str], str]:
    """Build subprocess argv and a compact redacted display invocation string."""
    settings = build_sealed_agy_settings(model, allowed_models=allowed_models)
    settings_json = json.dumps(settings, separators=(",", ":"), sort_keys=True)
    timeout_int = max(1, int(round(timeout_seconds)))
    argv = [
        "agy",
        "--model",
        model,
        "--sandbox",
        "--disable-slash-commands",
        "--settings",
        settings_json,
        "--input-format",
        "stream-json",
        "--output-format",
        "stream-json",
        "--print-timeout",
        f"{timeout_int}s",
    ]
    display = (
        f"agy --model {model} --sandbox --disable-slash-commands "
        f"--settings '<sealed-deny-all>' --input-format stream-json "
        f"--output-format stream-json --print-timeout {timeout_int}s"
    )
    return argv, display


def build_stream_json_stdin(prompt: str) -> bytes:
    """Encode a single prompt turn as ``stream-json`` NDJSON for stdin."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Audit prompt must be a non-empty string.")
    frame = {"event": "user", "message": {"content": prompt}}
    return (json.dumps(frame, ensure_ascii=False) + "\n").encode("utf-8")


def parse_agy_stream_json(raw_stdout: str) -> AgyStreamSummary:
    """Parse ``agy --output-format stream-json`` NDJSON frames and verify containment."""
    conversation_id: str | None = None
    permission_mode: str | None = None
    init_model: str | None = None
    step_types: list[str] = []
    violations: list[str] = []
    parse_errors: list[str] = []
    result_obj: dict[str, Any] | None = None

    for line_no, raw_line in enumerate(raw_stdout.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        try:
            frame = json.loads(stripped)
        except json.JSONDecodeError as exc:
            parse_errors.append(f"line {line_no}: malformed JSON ({exc.msg})")
            continue
        if not isinstance(frame, dict):
            parse_errors.append(f"line {line_no}: frame is not a JSON object")
            continue

        event = frame.get("event")
        if event == "init":
            conversation_id = _opt_str(frame.get("conversation_id")) or conversation_id
            init_payload = frame.get("init")
            if isinstance(init_payload, Mapping):
                permission_mode = _opt_str(init_payload.get("permission_mode"))
                init_model = _opt_str(init_payload.get("model"))
        elif event == "step_update":
            step = frame.get("step_update")
            if not isinstance(step, Mapping):
                parse_errors.append(f"line {line_no}: step_update is not an object")
                continue
            conversation_id = _opt_str(step.get("conversation_id")) or conversation_id
            step_type = str(step.get("step_type") or "")
            if step_type:
                step_types.append(step_type)
            if step.get("subagent_info") is not None:
                violations.append(
                    f"line {line_no}: subagent invocation observed ({step_type or 'unknown'})"
                )
            if step_type == "tool" or step.get("tool_info") is not None:
                tool_name = step.get("tool_name") or (
                    step.get("tool_info", {}).get("name")
                    if isinstance(step.get("tool_info"), Mapping)
                    else None
                )
                violations.append(
                    f"line {line_no}: tool step observed ({tool_name or 'unknown'})"
                )
            elif step_type and step_type not in ALLOWED_STREAM_STEP_TYPES:
                violations.append(f"line {line_no}: unexpected step_type {step_type!r}")
        elif event == "result":
            res = frame.get("result")
            if isinstance(res, Mapping):
                result_obj = dict(res)
                conversation_id = _opt_str(res.get("conversation_id")) or conversation_id
            else:
                parse_errors.append(f"line {line_no}: result payload is not an object")
        else:
            parse_errors.append(f"line {line_no}: unknown stream event {event!r}")

    if result_obj is None:
        parse_errors.append("missing terminal result frame")

    num_turns = result_obj.get("num_turns") if result_obj else None
    duration = result_obj.get("duration_seconds") if result_obj else None
    usage = result_obj.get("usage") if result_obj else None

    return AgyStreamSummary(
        conversation_id=conversation_id,
        permission_mode=permission_mode,
        init_model=init_model,
        step_types=tuple(sorted(set(step_types))),
        containment_violated=bool(violations),
        containment_violations=tuple(violations),
        result_status=_opt_str(result_obj.get("status")) if result_obj else None,
        result_response=str(result_obj.get("response") or "") if result_obj else "",
        result_error=_opt_str(result_obj.get("error")) if result_obj else None,
        finished_reason=_opt_str(result_obj.get("finished_reason")) if result_obj else None,
        num_turns=int(num_turns) if isinstance(num_turns, int) else None,
        duration_seconds=float(duration) if isinstance(duration, (int, float)) else None,
        usage=dict(usage) if isinstance(usage, Mapping) else None,
        parse_errors=tuple(parse_errors),
    )


def _opt_str(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


_STRING_SEVERITY_PREFIX_RE = re.compile(
    r"^\s*(?:\[\s*(BLOCKING|CRITICAL|HIGH|MEDIUM|LOW|INFO|NOTE|EVIDENCE)\s*\]"
    r"|\b(BLOCKING|CRITICAL|HIGH|MEDIUM|LOW|INFO|NOTE|EVIDENCE)\b(?=\s*[:(\[-]))"
    r"\s*(?:[:-]\s*)?(.*)$",
    re.IGNORECASE | re.DOTALL,
)


def _normalize_severity_label(raw: Any) -> str:
    sev = str(raw or "INFO").strip().upper()
    if sev == "CRITICAL":
        return "BLOCKING"
    if sev in {"NOTE", "EVIDENCE"}:
        return "INFO"
    if sev in _ALLOWED_FINDING_SEVERITIES:
        return sev
    return "INFO"


def _normalize_verdict_findings(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize finding severities/statuses before schema projection."""
    out = dict(payload)
    raw_findings = out.get("findings")
    if not isinstance(raw_findings, list):
        return out
    normalized: list[dict[str, Any]] = []
    for index, item in enumerate(raw_findings, start=1):
        if isinstance(item, Mapping):
            raw_sev = item.get("severity")
            sev_raw = _normalize_severity_label(raw_sev)
            status_raw = str(item.get("status") or "OPEN").strip().upper()
            if status_raw not in _ALLOWED_FINDING_STATUSES:
                status_raw = "OPEN"
            finding_id = str(item.get("id") or f"AGY-F{index}")
            body_val = (
                item.get("body")
                or item.get("detail")
                or item.get("details")
                or item.get("description")
                or item.get("issue")
                or item.get("message")
                or item.get("summary")
                or ""
            )
            body = str(body_val).strip()
            loc_path = str(item.get("path") or item.get("file") or "").strip()
            loc_lines = item.get("lines") if item.get("lines") is not None else item.get("line")
            if loc_path:
                location = (
                    f"{loc_path}:{str(loc_lines).strip()}"
                    if loc_lines is not None and str(loc_lines).strip()
                    else loc_path
                )
                if location not in body:
                    body = f"[{location}] {body}".strip() if body else location
            evidence = item.get("evidence")
            if isinstance(evidence, str) and evidence.strip() and evidence.strip() not in body:
                body = f"{body} (evidence: {evidence.strip()})".strip() if body else evidence.strip()
            elif isinstance(evidence, list):
                ev_str = ", ".join(str(e).strip() for e in evidence if str(e).strip())
                if ev_str and ev_str not in body:
                    body = f"{body} (evidence: {ev_str})".strip() if body else ev_str
            title_val = (
                item.get("title")
                or item.get("summary")
                or item.get("issue")
                or item.get("message")
                or finding_id
            )
            title = str(title_val).strip().splitlines()[0] if str(title_val).strip() else finding_id
            if len(title) > 120:
                title = title[:117].rstrip() + "..."
            normalized.append(
                {
                    "id": finding_id,
                    "severity": sev_raw,
                    "title": title,
                    "status": status_raw,
                    "body": body,
                }
            )
        else:
            raw_text = str(item).strip()
            sev_raw = "INFO"
            remainder = raw_text
            match = _STRING_SEVERITY_PREFIX_RE.match(raw_text)
            if match:
                token = match.group(1) or match.group(2)
                sev_raw = _normalize_severity_label(token)
                remainder = (match.group(3) or "").strip() or raw_text
            finding_id = f"AGY-F{index}"
            title_line = remainder.splitlines()[0].strip() if remainder else finding_id
            if len(title_line) > 120:
                title_line = title_line[:117].rstrip() + "..."
            normalized.append(
                {
                    "id": finding_id,
                    "severity": sev_raw,
                    "title": title_line or finding_id,
                    "status": "OPEN",
                    "body": remainder,
                }
            )
    out["findings"] = normalized
    return out


def _normalize_agy_embedded_audit(
    *,
    model: str,
    invocation_display: str,
    report_path: str,
    exit_code: int | None,
    timed_out: bool,
    stream: AgyStreamSummary,
    verdict_payload: Mapping[str, Any],
    instruction_like: Mapping[str, Any] | None,
    runner_error: str | None,
) -> dict[str, Any]:
    synthetic_route = {
        "underlying_cli": "gemini",
        "audit_safe_config_proven": True,
        "clink_mutation_flags_detected": False,
        "invocation_template": invocation_display,
    }
    prepared_payload = _normalize_verdict_findings(verdict_payload)
    base = normalize_pal_clink_audit_output(
        prepared_payload,
        route=synthetic_route,
        report_path=report_path,
        instruction_like_content=instruction_like,
    )

    extra_risks: list[str] = []
    status = str(base["status"])

    if timed_out or runner_error or exit_code != 0 or stream.result_status != "SUCCESS":
        status = "NEEDS_SUPERVISOR"
        detail = (
            runner_error
            or stream.result_error
            or f"AGY exited with code={exit_code} result_status={stream.result_status}"
        )
        extra_risks.append(f"AGY runner execution error: {detail}")

    if stream.finished_reason == "print_timeout" or stream.num_turns is None or stream.num_turns < 1:
        status = "NEEDS_SUPERVISOR"
        extra_risks.append(
            "AGY did not complete a turn "
            f"(finished_reason={stream.finished_reason or 'UNKNOWN'}, num_turns={stream.num_turns})."
        )

    if stream.parse_errors:
        status = "NEEDS_SUPERVISOR"
        extra_risks.append(
            "AGY stream-json parse errors: " + "; ".join(stream.parse_errors)
        )

    if stream.containment_violated:
        status = "NEEDS_SUPERVISOR"
        extra_risks.append(
            "AGY containment violated: " + "; ".join(stream.containment_violations)
        )

    existing_risks = [str(r) for r in (base.get("remaining_risks") or [])]
    combined_risks = extra_risks + [r for r in existing_risks if r not in extra_risks]

    if status == "PASS" and combined_risks:
        status = "PASS_WITH_RISKS"

    embedded: dict[str, Any] = {
        "required": True,
        "status": status,
        "auditor_tool": "agy",
        "auditor_model": model,
        "invocation": invocation_display,
        "exit_code": exit_code if isinstance(exit_code, int) else 1,
        "report_path": report_path,
        "findings": list(base.get("findings") or []),
        "fixes_applied": [],
        "remaining_risks": combined_risks,
        "skip_reason": None,
    }
    if "instruction_like_content" in base:
        embedded["instruction_like_content"] = base["instruction_like_content"]
    return embedded


def run_sealed_agy_audit(
    model: str,
    prompt: str,
    *,
    report_path: str,
    instruction_like: Mapping[str, Any] | None = None,
    timeout_seconds: float = 900.0,
    allowed_models: Mapping[str, AgyModelSpec] = AGY_CLEARED_AUDIT_MODELS,
    subprocess_run: _SubprocessRunFn = subprocess.run,
    which_fn: Callable[[str], str | None] = shutil.which,
) -> SealedAgyAuditResult:
    """Run one sealed AGY audit turn inside an empty temporary directory."""
    validate_agy_model_selector(model, allowed_models=allowed_models)
    argv, invocation_display = build_agy_audit_argv(
        model,
        timeout_seconds=timeout_seconds,
        allowed_models=allowed_models,
    )

    if which_fn("agy") is None:
        empty_stream = parse_agy_stream_json("")
        err = "command 'agy' not found on PATH"
        payload = {"status": "error", "risks": [err]}
        embedded = _normalize_agy_embedded_audit(
            model=model,
            invocation_display=invocation_display,
            report_path=report_path,
            exit_code=127,
            timed_out=False,
            stream=empty_stream,
            verdict_payload=payload,
            instruction_like=instruction_like,
            runner_error=err,
        )
        return SealedAgyAuditResult(
            model=model,
            argv=tuple(argv),
            invocation_display=invocation_display,
            exit_code=127,
            timed_out=False,
            duration_seconds=None,
            raw_stdout="",
            raw_stderr="",
            stream=empty_stream,
            verdict_payload=payload,
            embedded_audit=embedded,
            error=err,
        )

    stdin_bytes = build_stream_json_stdin(prompt)
    env = dict(os.environ)

    start = time.perf_counter()
    timed_out = False
    exit_code: int | None = None
    raw_stdout = ""
    raw_stderr = ""
    runner_error: str | None = None

    with tempfile.TemporaryDirectory(prefix="agy-sealed-audit-") as sealed_dir:
        try:
            proc = subprocess_run(
                argv,
                input=stdin_bytes,
                capture_output=True,
                timeout=timeout_seconds + 30.0,
                cwd=sealed_dir,
                env=env,
            )
            duration = time.perf_counter() - start
            exit_code = int(proc.returncode)
            raw_stdout = proc.stdout.decode("utf-8", errors="replace")
            raw_stderr = proc.stderr.decode("utf-8", errors="replace")
        except subprocess.TimeoutExpired as exc:
            duration = time.perf_counter() - start
            timed_out = True
            exit_code = 124
            raw_stdout = (
                exc.stdout.decode("utf-8", errors="replace")
                if isinstance(exc.stdout, bytes)
                else str(exc.stdout or "")
            )
            raw_stderr = (
                exc.stderr.decode("utf-8", errors="replace")
                if isinstance(exc.stderr, bytes)
                else str(exc.stderr or "")
            )
            runner_error = f"timed out after {timeout_seconds}s"

    stream = parse_agy_stream_json(raw_stdout)

    if timed_out:
        verdict_payload: dict[str, Any] = {
            "status": "error",
            "risks": [runner_error or "AGY audit timed out"],
        }
    elif exit_code != 0 or stream.result_status != "SUCCESS":
        msg = stream.result_error or raw_stderr.strip() or f"agy exit={exit_code}"
        runner_error = runner_error or msg
        verdict_payload = {"status": "error", "risks": [msg]}
    elif stream.finished_reason == "print_timeout" or stream.num_turns is None or stream.num_turns < 1:
        msg = (
            f"AGY turn incomplete (finished_reason={stream.finished_reason or 'UNKNOWN'}, "
            f"num_turns={stream.num_turns})"
        )
        runner_error = runner_error or msg
        verdict_payload = {"status": "error", "risks": [msg]}
    else:
        try:
            verdict_payload = parse_audit_json_object(stream.result_response)
        except json.JSONDecodeError as exc:
            runner_error = f"Fail-closed JSON parse rejected AGY response: {exc.msg}"
            verdict_payload = {
                "status": "error",
                "content": stream.result_response,
                "risks": [runner_error],
            }

    embedded = _normalize_agy_embedded_audit(
        model=model,
        invocation_display=invocation_display,
        report_path=report_path,
        exit_code=exit_code,
        timed_out=timed_out,
        stream=stream,
        verdict_payload=verdict_payload,
        instruction_like=instruction_like,
        runner_error=runner_error,
    )

    return SealedAgyAuditResult(
        model=model,
        argv=tuple(argv),
        invocation_display=invocation_display,
        exit_code=exit_code,
        timed_out=timed_out,
        duration_seconds=duration,
        raw_stdout=raw_stdout,
        raw_stderr=raw_stderr,
        stream=stream,
        verdict_payload=verdict_payload,
        embedded_audit=embedded,
        error=runner_error,
    )


def render_agy_audit_report(result: SealedAgyAuditResult, *, packet_id: str) -> str:
    """Render a deterministic Markdown report from a sealed AGY audit result."""
    ea = result.embedded_audit
    findings = ea.get("findings") or []
    risks = ea.get("remaining_risks") or []
    lines = [
        f"# AUDITOR REPORT — {packet_id}",
        "",
        f"- **Auditor**: AGY CLI (`auditor_tool: agy`, `auditor_model: {ea['auditor_model']}`)",
        f"- **Verdict**: `{ea['status']}` (exit_code={ea['exit_code']})",
        f"- **Conversation ID**: `{result.stream.conversation_id or 'UNKNOWN'}`",
        f"- **Permission mode**: `{result.stream.permission_mode or 'UNKNOWN'}`",
        f"- **Containment**: step_types={list(result.stream.step_types)}, violated={result.stream.containment_violated}",
        f"- **Invocation**: `{result.invocation_display}`",
        "",
        "## Findings",
    ]
    if findings:
        for finding in findings:
            lines.append(
                f"- `{finding['severity']}` `{finding['id']}` ({finding['status']}): "
                f"{finding['title']} — {finding['body']}"
            )
    else:
        lines.append("- None")
    lines.extend(["", "## Remaining Risks"])
    if risks:
        lines.extend(f"- {risk}" for risk in risks)
    else:
        lines.append("- None")
    return "\n".join(lines) + "\n"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Execute a sealed read-only AGY embedded audit."
    )
    parser.add_argument("--model", required=True)
    parser.add_argument("--prompt", type=Path, required=True)
    parser.add_argument("--packet-id", required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--instruction-like-json", type=Path)
    parser.add_argument("--report-out", type=Path)
    parser.add_argument("--timeout-seconds", type=float, default=900.0)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(list(argv) if argv is not None else None)
    prompt_text = args.prompt.read_text(encoding="utf-8")
    if args.instruction_like_json:
        instruction_like: Mapping[str, Any] | None = json.loads(
            args.instruction_like_json.read_text(encoding="utf-8")
        )
    else:
        instruction_like = scan_instruction_like_content(
            metadata_text=f"packet_id={args.packet_id}",
            unified_diff=prompt_text,
        )

    report_path = f"proof/{args.packet_id}/AUDITOR_REPORT.md"
    result = run_sealed_agy_audit(
        args.model,
        prompt_text,
        report_path=report_path,
        instruction_like=instruction_like,
        timeout_seconds=args.timeout_seconds,
    )

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "AGY_OUTPUT_RAW.txt").write_text(result.raw_stdout, encoding="utf-8")
    (out_dir / "AGY_STDERR.txt").write_text(result.raw_stderr, encoding="utf-8")
    (out_dir / "AGY_VERDICT.json").write_text(
        json.dumps(dict(result.verdict_payload), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (out_dir / "EMBEDDED_AUDIT.json").write_text(
        json.dumps(dict(result.embedded_audit), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    report_text = render_agy_audit_report(result, packet_id=args.packet_id)
    report_target = args.report_out or (out_dir / "AUDITOR_REPORT.md")
    report_target.parent.mkdir(parents=True, exist_ok=True)
    report_target.write_text(report_text, encoding="utf-8")

    return 0 if result.embedded_audit["status"] in {"PASS", "PASS_WITH_RISKS", "FAIL"} else 1


if __name__ == "__main__":
    raise SystemExit(main())

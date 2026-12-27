from __future__ import annotations

import argparse
import contextlib
import html
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import time
from collections import defaultdict, deque
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple, Callable

from .action_model import allowed_actions_for_result
from .github_api import BOT_AUTHORS, GitHubClient, RemoteCheckLogEvidence, ci_status, summarize_checks, thread_counters
from .policy import PolicyError, load_effective_policy, policy_artifact_payload, policy_fingerprint
from .runtime import CommandResult, append_command_log, append_live_log, execute_or_dry_run, fingerprint_payload, pid_is_running, run_command, run_id, shell_join, snapshot_environment, utc_now, write_json, write_text
from .schema import ARTIFACT_VERSION, ArtifactMeta, BlockerType, FallbackReason, Finding, FindingSeverity, Fingerprint, MergeDecision, MergeActionType, OverrideRecord, PhaseRecord, PRResult, PRState, PRStateData, POLICY_SCHEMA_VERSION, PreflightCheck, PreflightResult, PullRequestState, QueueOrderingLayer, ReviewThread, RunManifest, ThreadComment, ThreadDisposition, ThreadDispositionType, TruthSource, ValidationReport, ValidationStatus, ValidationStepResult, TOOL_VERSION
from .validation import run_validation, validation_report_md
from .strategy_library import STRATEGY_LIBRARY, select_strategy, StrategyAssignment, TRAIN_ELIGIBLE_STRATEGIES, STRATEGY_EXECUTION_ORDER
from .steward_gate import StewardGateResult, steward_gate



from .preflight import preflight, manifest_for_run, write_manifest, build_run_paths, pr_dir_for
from .plan_builder import artifact_meta, decision_basis_payload, plan_fingerprint, findings_from_pr_state, truth_sources_for, summarize_findings, explain_findings, build_plan_result, render_operator_summary, write_pr_state_artifact, _inflate_pr_result
from .classification import _status_value, _severity_value, _state_value, ensure_transition, classify_pr, risk_score, build_pr_state, lifecycle_for_findings, has_conflicts, CLASS_PRIORITY, VALID_TRANSITIONS, TRUTH_PRECEDENCE
from .queue import parse_pr_id_args, priority_key, build_dependency_edges, sort_states, apply_priority_preferences, snapshot_payload, require_clean_worktree, acquire_queue_lock, release_queue_lock, QUEUE_LOCK_PATH
from .thread_resolution import (
    latest_comment,
    contains_marker,
    has_newer_objection,
    has_resolution_signal,
    is_implementable_comment,
    decide_thread_disposition,
    graphql_escape,
    graph_reply_to_thread,
    graph_resolve_thread,
    _graphql_mutation_ok,
    _is_rate_limited,
    _execute_thread_graphql,
    apply_thread_dispositions,
    resolve_verified_threads,
)
from .conflict import (
    read_file_at_ref,
    maybe_sync_canonical_file,
    resolve_conflict_markers,
    apply_suggestion_to_file,
    comment_prefers_conflict_side,
    extract_suggestion_block,
    conflict_files,
    pr_changed_files,
    scan_files_for_conflict_markers,
    conflict_excerpt,
    recent_file_history,
    build_conflict_analysis,
    recommend_conflict_strategy,
    conflict_recovery_state,
)
from .merge import checks_green, wait_for_green_checks, checks_blocker_reason, decide_merge_action, run_merge_with_fallback, serialize_check_payload
from .worktree import prepare_worktree, cleanup_worktree, ensure_worktree_matches_pr_head, attempt_rebase, attempt_speculative_rebase, push_rebased_head, auto_recover_rebase_conflicts

__all__ = ['queue_scan', 'queue_scan_internal', 'pr_plan', 'pr_apply', 'pr_merge', 'pr_approve', 'pr_ready', '_get_ops_engine', '_derive_allowed_actions', 'queue_drain', 'stage_and_push_if_needed', 'update_remaining_pr_bases', 'require_steward_remediation_gate', 'require_steward_finalization_gate', 'global_fix_prs_allowed']

def stage_and_push_if_needed(*, worktree_path: Path, head_ref: str, active_run_id: str, pr_id: int, execute: bool, commands_log: Path, policy: Dict[str, Any], log: Optional[Callable] = None) -> bool:
    def _log(msg: str):
        if log:
            log(msg)
    
    timeout_seconds = int(policy.get("timeouts", {}).get("subprocess_seconds", 600) or 600)
    
    if not execute:
        status = run_command(["git", "status", "--porcelain"], cwd=worktree_path, timeout_seconds=timeout_seconds)
        return bool(status.stdout.strip())
        
    _log("Staging all changes (including untracked and renames)...")
    add = run_command(["git", "add", "-A"], cwd=worktree_path, timeout_seconds=timeout_seconds)
    append_command_log(commands_log, add)
    if add.returncode != 0:
        _log(f"Git add failed: {add.stderr}")
        return False
        
    status = run_command(["git", "status", "--porcelain"], cwd=worktree_path, timeout_seconds=timeout_seconds)
    if not status.stdout.strip():
        _log("No changes detected after staging.")
        return False
        
    _log("Committing address thread suggestions...")
    commit = run_command(["git", "commit", "-m", f"review-response: address thread suggestions (pr-merge/{active_run_id}/PR-{pr_id})"], cwd=worktree_path, timeout_seconds=timeout_seconds)
    append_command_log(commands_log, commit)
    if commit.returncode != 0:
        _log(f"Git commit failed: {commit.stderr}")
        return False
        
    _log(f"Pushing to origin HEAD:{head_ref}...")
    push = run_command(["git", "push", "origin", f"HEAD:{head_ref}", "--force-with-lease"], cwd=worktree_path, timeout_seconds=timeout_seconds)
    append_command_log(commands_log, push)
    if push.returncode != 0:
        _log(f"Git push failed: {push.stderr}")
        return False
        
    _log("Push successful.")
    return True

def update_remaining_pr_bases(*, remaining: Iterable[int], execute: bool, repo: Optional[str], commands_log: Path, repo_root: Path, policy: Dict[str, Any]) -> List[Dict[str, Any]]:
    updates: List[Dict[str, Any]] = []
    timeout_seconds = int(policy.get("timeouts", {}).get("subprocess_seconds", 600) or 600)
    for pr_id in remaining:
        command = ["gh", "pr", "update-branch", str(pr_id), "--rebase"]
        if repo:
            command.extend(["--repo", repo])
        result = execute_or_dry_run(command, execute=execute, cwd=repo_root, commands_log=commands_log, timeout_seconds=timeout_seconds)
        updates.append({"pr_id": pr_id, "command": command, "returncode": result.returncode, "stdout": result.stdout.strip(), "stderr": result.stderr.strip()})
    return updates


def _load_pr_context(
    *, client: GitHubClient, pr_id: int, raw: Optional[Dict[str, Any]] = None
) -> Tuple[Dict[str, Any], List[ReviewThread], PullRequestState, Dict[str, Any]]:
    payload = dict(raw) if raw is not None else client.fetch_pr(pr_id)
    threads = client.fetch_review_threads(pr_id)
    unresolved_total, active_threads, outdated_threads = thread_counters(threads)
    pr = build_pr_state(payload, unresolved_total, active_threads, outdated_threads)
    check_payload = client.query_checks(pr.pr_id, pr_payload=payload)
    return payload, threads, pr, check_payload


def _refresh_client_state(client: GitHubClient, pr_id: int) -> None:
    client.invalidate(f"pr:{pr_id}")
    client.invalidate(f"threads:{pr_id}")
    client.invalidate("open_prs:")


def _gemini_ci_remediation_command(prompt: str) -> List[str]:
    # Gemini CLI no longer accepts --skill in headless mode, so the runbook
    # must live in the prompt and the invocation stays prompt-only.
    return ["gemini", "--skip-trust", "--prompt", prompt, "--yolo"]


_GEMINI_AUTH_ENV_ALLOWLIST = (
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "GOOGLE_APPLICATION_CREDENTIALS",
    "GOOGLE_GENAI_USE_VERTEXAI",
    "GOOGLE_GENAI_USE_GCA",
    "GOOGLE_CLOUD_PROJECT",
    "GOOGLE_CLOUD_LOCATION",
    "GEMINI_MODEL",
    "GEMINI_DEBUG",
    "GEMINI_CLI_TRUST_WORKSPACE",
)


def _sanitize_for_prompt(text: str, max_length: int = 4000) -> str:
    """Reduce prompt-injection surface in untrusted CI log content.

    Replaces fence-breaking triple backticks so the content can't escape its
    enclosing ``` block, and length-caps to keep the prompt bounded. The
    rest of the input is left intact so legitimate signal (stack frames,
    file paths, error class names) still reaches the remediation agent.
    """
    if not text:
        return ""
    sanitized = text.replace("```", "''' ")
    if len(sanitized) > max_length:
        sanitized = "[truncated]\n" + sanitized[-(max_length - len("[truncated]\n")) :]
    return sanitized


@contextlib.contextmanager
def _isolated_gemini_home_env() -> Iterable[Dict[str, str]]:
    """
    Run Gemini in a minimal temporary HOME with a constrained environment.

    A tight allowlist of Gemini auth/config env vars is forwarded so the CLI
    can authenticate via the operator's intentional secret (typically
    GEMINI_API_KEY in CI). Repository-side env vars (PYTHONPATH, VIRTUAL_ENV,
    service URLs, test credentials, etc.) are deliberately not forwarded:
    Gemini operates on a stripped environment and the queue-drain caller
    runs its own pre-checks and final verification with the real env.
    """
    with tempfile.TemporaryDirectory(prefix="dopemux-gemini-home-") as temp_home:
        temp_home_path = Path(temp_home)

        env: Dict[str, str] = {
            "HOME": str(temp_home_path),
            "XDG_CONFIG_HOME": str(temp_home_path / ".config"),
            "PATH": os.environ.get("PATH", ""),
            "LANG": os.environ.get("LANG", "C.UTF-8"),
            "LC_ALL": os.environ.get("LC_ALL", "C.UTF-8"),
            "TERM": os.environ.get("TERM", "xterm"),
        }
        for key in _GEMINI_AUTH_ENV_ALLOWLIST:
            value = os.environ.get(key)
            if value:
                env[key] = value
        yield env


def _inflate_result_from_state_path(state_path: Path) -> Optional[PRResult]:
    try:
        payload = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    try:
        return PRResult(**_inflate_pr_result(payload))
    except Exception:
        return None


def _validation_state_is_reusable(result: PRResult, pr: PullRequestState) -> bool:
    prior_pr = result.pr_state
    if prior_pr.pr_id != pr.pr_id:
        return False
    if not prior_pr.head_sha or prior_pr.head_sha != pr.head_sha:
        return False
    if not prior_pr.base_sha or prior_pr.base_sha != pr.base_sha:
        return False
    if result.validation_report is None:
        return False
    return (
        _status_value(result.validation_report.status)
        != ValidationStatus.NOT_EXECUTED.value
    )


def _reusable_prior_result(
    *, out_dir: str, active_run_id: str, pr: PullRequestState
) -> Optional[PRResult]:
    root = Path(out_dir)
    current_state = root / f"run_{active_run_id}" / "pr" / str(pr.pr_id) / "STATE.json"
    candidates: List[Path] = []
    if current_state.exists():
        candidates.append(current_state)
    historical = sorted(
        (
            path
            for path in root.glob(f"run_*/pr/{pr.pr_id}/STATE.json")
            if path != current_state
        ),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    candidates.extend(historical)
    for state_path in candidates:
        prior_result = _inflate_result_from_state_path(state_path)
        if prior_result and _validation_state_is_reusable(prior_result, pr):
            return prior_result
    return None


def _threads_resolved_locally(result: Optional[PRResult]) -> bool:
    if result is None:
        return False
    return any(
        finding.finding_type == "threads_resolved_locally"
        for finding in result.findings
    )


def _applied_threads_resolved_locally(
    dispositions: Iterable[ThreadDisposition],
) -> bool:
    resolving_dispositions = {
        ThreadDispositionType.IMPLEMENT.value,
        ThreadDispositionType.AGENTIC_FIX.value,
        ThreadDispositionType.AUTO_RESOLVE_OUTDATED.value,
    }
    return any(
        disposition.applied
        and _state_value(disposition.disposition) in resolving_dispositions
        for disposition in dispositions
    )


def _resolve_applied_threads_after_validation(
    *,
    applied_threads: Iterable[ThreadDisposition],
    validation: ValidationReport,
    execute: bool,
    commands_log: Path,
    repo_root: Path,
    policy: Dict[str, Any],
) -> bool:
    if not validation.passed or not execute:
        return False
    applied_thread_list = list(applied_threads)
    if not _applied_threads_resolved_locally(applied_thread_list):
        return False
    return bool(
        resolve_verified_threads(
            dispositions=applied_thread_list,
            execute=execute,
            commands_log=commands_log,
            repo_root=repo_root,
            policy=policy,
        )
    )


def _with_operator_state(
    result: PRResult, operator_state: str, *, detail: str = ""
) -> PRResult:
    artifacts = dict(result.artifacts)
    artifacts["operator_state"] = operator_state
    if detail:
        artifacts["operator_state_detail"] = detail
    lifecycle_state = (
        PRState.QUEUED_FOR_MERGE.value
        if operator_state == "queued_for_merge"
        else result.lifecycle_state
    )
    return replace(result, lifecycle_state=lifecycle_state, artifacts=artifacts)


IMPLEMENTER_BLOCKERS = {
    "UNRESOLVED_REVIEW_THREAD",
    "FAILED_CHECK",
    "REQUEST_CHANGES",
    "REVIEW_ITEM_MUST_FIX",
    "ACTIVE_THREAD",
    "REQUIRED_CHECK_FAILED",
    "CONFLICT_DETECTED",
}


def global_fix_prs_allowed(policy: Dict[str, Any]) -> bool:
    return bool(policy.get("steward_gate", {}).get("allow_global_fix_prs", False))


def _steward_gate_now(value: Any) -> Optional[datetime]:
    if value is None or isinstance(value, datetime):
        return value
    if isinstance(value, str):
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    raise TypeError("now must be a datetime, ISO timestamp string, or None")


def _steward_artifact_path(
    raw_path: Any,
    *,
    pr_dir: Path,
    pr_id: int,
    path_key: str,
) -> Path:
    if not raw_path:
        raise ValueError(f"steward_gate.{path_key} is required")
    out_dir = _steward_out_dir_from_pr_dir(pr_dir, pr_id=pr_id)
    rendered = str(raw_path).format(
        out_dir=str(out_dir),
        pr_dir=str(pr_dir),
        pr_id=pr_id,
    )
    path = Path(rendered)
    if "{out_dir}" in str(raw_path) or "{pr_dir}" in str(raw_path):
        return path
    return path if path.is_absolute() else out_dir / path


def _steward_out_dir_from_pr_dir(pr_dir: Path, *, pr_id: int) -> Path:
    if (
        pr_dir.parent.name == "pr"
        and pr_dir.parent.parent.name.startswith("run_")
        and pr_dir.parent.parent.parent != pr_dir.parent.parent
    ):
        return pr_dir.parent.parent.parent
    if pr_dir.name == str(pr_id):
        return pr_dir.parent
    return pr_dir


def require_steward_remediation_gate(
    *,
    pr: PullRequestState,
    policy: Dict[str, Any],
    pr_dir: Path,
    now: Any = None,
) -> StewardGateResult:
    gate_policy = policy.get("steward_gate", {})
    try:
        merge_readiness_path = _steward_artifact_path(
            gate_policy.get("merge_readiness_path"),
            pr_dir=pr_dir,
            pr_id=pr.pr_id,
            path_key="merge_readiness_path",
        )
        audit_proof_path = _steward_artifact_path(
            gate_policy.get("audit_proof_path"),
            pr_dir=pr_dir,
            pr_id=pr.pr_id,
            path_key="audit_proof_path",
        )
    except ValueError as exc:
        return StewardGateResult(
            allowed=False,
            reason_code="DENY_STEWARD_ARTIFACT_PATH_UNCONFIGURED",
            required_class="REMEDIATION",
            evidence={"error": str(exc)},
        )
    result = steward_gate(
        head_sha=pr.head_sha,
        required_class="REMEDIATION",
        merge_readiness_path=merge_readiness_path,
        audit_proof_path=audit_proof_path,
        now=_steward_gate_now(now),
        ttl_seconds=int(gate_policy.get("artifact_ttl_seconds", 3600) or 3600),
    )
    if not result.allowed:
        return result

    try:
        readiness = json.loads(merge_readiness_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as exc:
        return StewardGateResult(
            allowed=False,
            reason_code="DENY_ARTIFACT_UNREADABLE",
            required_class="REMEDIATION",
            evidence={"error": type(exc).__name__},
        )
    blockers = [
        str(item)
        for item in readiness.get("blockers", [])
        if isinstance(item, str) and item
    ]
    implementer_blockers = [
        blocker for blocker in blockers if blocker in IMPLEMENTER_BLOCKERS
    ]
    if not implementer_blockers:
        return StewardGateResult(
            allowed=False,
            reason_code="DENY_NO_IMPLEMENTER_BLOCKER",
            required_class="REMEDIATION",
            evidence={**dict(result.evidence), "blockers": blockers},
        )
    return StewardGateResult(
        allowed=True,
        reason_code=result.reason_code,
        required_class=result.required_class,
        evidence={**dict(result.evidence), "implementer_blockers": implementer_blockers},
    )


def require_steward_finalization_gate(
    *,
    pr: PullRequestState,
    expected_repo: Optional[str] = None,
    github_client: Optional[GitHubClient] = None,
    policy: Dict[str, Any],
    pr_dir: Path,
    now: Any = None,
) -> StewardGateResult:
    gate_policy = policy.get("steward_gate", {})
    resolved_repo = expected_repo
    if not resolved_repo and github_client is not None:
        try:
            resolved_repo = github_client.resolve_repo_slug()
            github_client.repo = resolved_repo
        except Exception as exc:
            return StewardGateResult(
                allowed=False,
                reason_code="DENY_MISSING_CALLER_IDENTITY",
                required_class="FINALIZATION",
                evidence={"error": type(exc).__name__},
            )
    try:
        merge_readiness_path = _steward_artifact_path(
            gate_policy.get("merge_readiness_path"),
            pr_dir=pr_dir,
            pr_id=pr.pr_id,
            path_key="merge_readiness_path",
        )
        audit_proof_path = _steward_artifact_path(
            gate_policy.get("audit_proof_path"),
            pr_dir=pr_dir,
            pr_id=pr.pr_id,
            path_key="audit_proof_path",
        )
    except ValueError as exc:
        return StewardGateResult(
            allowed=False,
            reason_code="DENY_STEWARD_ARTIFACT_PATH_UNCONFIGURED",
            required_class="FINALIZATION",
            evidence={"error": str(exc)},
        )
    result = steward_gate(
        head_sha=pr.head_sha,
        required_class="FINALIZATION",
        expected_repo=resolved_repo,
        expected_pr=pr.pr_id,
        expected_base_sha=pr.base_sha,
        github_client=github_client,
        merge_readiness_path=merge_readiness_path,
        audit_proof_path=audit_proof_path,
        now=_steward_gate_now(now),
        ttl_seconds=int(gate_policy.get("artifact_ttl_seconds", 3600) or 3600),
    )
    if not result.allowed:
        return result
    return StewardGateResult(
        allowed=True,
        reason_code=result.reason_code,
        required_class=result.required_class,
        evidence=dict(result.evidence),
    )


def _write_steward_finalization_gate_artifact(
    *,
    pr_dir: Path,
    gate_result: StewardGateResult,
) -> None:
    write_json(
        pr_dir / "STEWARD_FINALIZATION_GATE.json",
        {
            "allowed": gate_result.allowed,
            "reason_code": gate_result.reason_code,
            "required_class": gate_result.required_class,
            "evidence": dict(gate_result.evidence),
        },
    )


def _steward_gate_blocked_result(
    *,
    active_run_id: str,
    pr: PullRequestState,
    threads: List[ReviewThread],
    check_payload: Dict[str, Any],
    validation: ValidationReport,
    policy: Dict[str, Any],
    gate_result: StewardGateResult,
    pr_dir: Path,
) -> PRResult:
    result = build_plan_result(
        active_run_id=active_run_id,
        pr=pr,
        threads=threads,
        check_payload=check_payload,
        validation_report=validation,
        policy=policy,
    )
    result = _with_operator_state(
        result,
        "steward_remediation_blocked",
        detail=gate_result.reason_code,
    )
    write_json(
        pr_dir / "STEWARD_REMEDIATION_GATE.json",
        {
            "allowed": gate_result.allowed,
            "reason_code": gate_result.reason_code,
            "required_class": gate_result.required_class,
            "evidence": dict(gate_result.evidence),
        },
    )
    write_pr_state_artifact(pr_dir, result)
    return result


def _merge_prepared_result(
    *,
    args: argparse.Namespace,
    client: GitHubClient,
    repo_root: Path,
    policy: Dict[str, Any],
    pr_root: Path,
    active_run_id: str,
    prepared_result: PRResult,
    progress_callback: Optional[Callable[[str, str], None]] = None,
) -> PRResult:
    def log(msg: str, s_type: str = "INFO"):
        if progress_callback:
            progress_callback(msg, s_type)

    decision = prepared_result.merge_decision or MergeDecision(
        action=MergeActionType.BLOCKED,
        command=[],
        reason="Prepared result did not produce a merge decision.",
        reason_code="missing_merge_decision",
    )
    if _state_value(decision.action) == MergeActionType.BLOCKED.value:
        raise RuntimeError(decision.reason or "Merge blocked by current findings.")

    pr_id = prepared_result.pr_state.pr_id
    pr_dir = pr_dir_for(pr_root, pr_id)
    commands_log = pr_dir / "COMMANDS_RUN.txt"
    resolved_repo: Optional[str] = None

    if bool(getattr(args, "execute", False)):
        try:
            resolved_repo = client.repo or client.resolve_repo_slug()
            client.repo = resolved_repo
        except Exception as exc:
            gate_result = StewardGateResult(
                allowed=False,
                reason_code="DENY_MISSING_CALLER_IDENTITY",
                required_class="FINALIZATION",
                evidence={"error": type(exc).__name__},
            )
            _write_steward_finalization_gate_artifact(
                pr_dir=pr_dir,
                gate_result=gate_result,
            )
            raise RuntimeError(
                f"Steward finalization gate denied merge: {gate_result.reason_code}"
            )
        gate_result = require_steward_finalization_gate(
            pr=prepared_result.pr_state,
            expected_repo=resolved_repo,
            github_client=client,
            policy=policy,
            pr_dir=pr_dir,
        )
        _write_steward_finalization_gate_artifact(
            pr_dir=pr_dir,
            gate_result=gate_result,
        )
        if not gate_result.allowed:
            raise RuntimeError(
                f"Steward finalization gate denied merge: {gate_result.reason_code}"
            )

    log("Executing merge command...")
    executed_decision = run_merge_with_fallback(
        decision=decision,
        pr_id=pr_id,
        execute=bool(getattr(args, "execute", False)),
        repo=resolved_repo or getattr(args, "repo", None),
        commands_log=commands_log,
        repo_root=repo_root,
        policy=policy,
        client=client,
        expected_head_oid=prepared_result.pr_state.head_sha,
    )
    if _state_value(executed_decision.action) == MergeActionType.BLOCKED.value:
        raise RuntimeError(executed_decision.reason)

    _refresh_client_state(client, pr_id)
    raw, threads, pr, check_payload = _load_pr_context(client=client, pr_id=pr_id)
    
    # Check if prepared_result had locally resolved threads
    threads_resolved = any(
        f.finding_type == "threads_resolved_locally" 
        for f in getattr(prepared_result, "findings", [])
    )
    
    result = build_plan_result(
        active_run_id=active_run_id,
        pr=pr,
        threads=threads,
        check_payload=check_payload,
        validation_report=prepared_result.validation_report
        or ValidationReport(
            status=ValidationStatus.NOT_EXECUTED,
            required_for_merge_ready=bool(
                policy.get("validation", {}).get(
                    "require_local_validation_for_merge_ready", True
                )
            ),
            steps=[],
            attempts=0,
            remediation_applied=False,
        ),
        policy=policy,
        threads_resolved_locally=threads_resolved,
    )
    result = replace(result, merge_decision=executed_decision)
    write_pr_state_artifact(pr_dir, result)
    if _state_value(executed_decision.action) in (MergeActionType.AUTO_MERGE_FALLBACK.value, MergeActionType.AUTO_MERGE_ENABLE.value):
        log("Auto-merge handoff successful", "SUCCESS")
    else:
        log("Merge successful", "SUCCESS")
    return result

def queue_scan_internal(args: argparse.Namespace, client: GitHubClient, policy: Dict[str, Any], active_run_id: str) -> List[PRResult]:
    repo_root = Path.cwd()
    run_dir, queue_dir, pr_root = build_run_paths(args.out_dir, active_run_id)
    repo_slug = client.resolve_repo_slug()
    
    raws = client.fetch_open_prs(int(args.limit))
    states: List[PullRequestState] = []
    results: List[PRResult] = []
    for raw in raws:
        _, threads, pr, check_payload = _load_pr_context(
            client=client, pr_id=int(raw["number"]), raw=raw
        )
        prior_result = _reusable_prior_result(
            out_dir=args.out_dir,
            active_run_id=active_run_id,
            pr=pr,
        )
        validation = (
            prior_result.validation_report
            if prior_result and prior_result.validation_report is not None
            else ValidationReport(
                status=ValidationStatus.NOT_EXECUTED,
                required_for_merge_ready=bool(policy.get("validation", {}).get("require_local_validation_for_merge_ready", True)),
                steps=[],
                attempts=0,
                remediation_applied=False,
            )
        )
        results.append(
            build_plan_result(
                active_run_id=active_run_id,
                pr=pr,
                threads=threads,
                check_payload=check_payload,
                validation_report=validation,
                policy=policy,
                previous_result=(
                    prior_result.to_dict() if prior_result is not None else None
                ),
                threads_resolved_locally=_threads_resolved_locally(prior_result),
            )
        )
        states.append(pr)
    
    # Apply ordering logic
    ordered, layers, edges, cycle = sort_states(
        apply_priority_preferences(
            states, 
            only_ids=parse_pr_id_args(getattr(args, "only", []) or []), 
            prioritize_ids=parse_pr_id_args(getattr(args, "prioritize", []) or [])
        ), 
        args.strategy,
        policy=policy
    )
    ordered_ids = [state.pr_id for state in ordered]

    result_by_id = {item.pr_state.pr_id: item for item in results}
    results = [
        result_by_id[pr_id]
        for pr_id in ordered_ids
        if pr_id in result_by_id
    ]
    
    # Snapshot for persistence
    write_json(queue_dir / "QUEUE_SNAPSHOT.json", {
        "meta": artifact_meta(repo_root=repo_root, repo_slug=repo_slug, run_identifier=active_run_id).to_dict(),
        "states": snapshot_payload(states),
        "cache": client.cache_summary()
    })
    write_json(queue_dir / "ORDERING_PLAN.json", {
        "meta": artifact_meta(repo_root=repo_root, repo_slug=repo_slug, run_identifier=active_run_id).to_dict(),
        "strategy": args.strategy,
        "cycle_detected": cycle,
        "layers": [layer.to_dict() for layer in layers],
        "edges": edges,
        "ordered_pr_ids": ordered_ids
    })
    write_json(run_dir / "POLICY_EFFECTIVE.json", policy_artifact_payload(policy))
    
    return results

def queue_scan(args: argparse.Namespace) -> int:
    repo_root = Path.cwd()
    active_run_id = getattr(args, "run_id", None) or run_id()
    run_dir, queue_dir, pr_root = build_run_paths(args.out_dir, active_run_id)
    policy = load_effective_policy(repo_root, explicit_path=getattr(args, "policy", None))
    client = GitHubClient(repo=getattr(args, "repo", None), repo_root=repo_root, policy=policy)
    repo_slug = client.resolve_repo_slug()
    
    manifest = manifest_for_run(active_run_id=active_run_id, mode="queue-scan", repo_root=repo_root, repo_slug=repo_slug, policy=policy)
    
    results = queue_scan_internal(args, client, policy, active_run_id)
    
    manifest.completed_phases.append("queue-scan")
    manifest.artifact_pointers.update({
        "queue_snapshot": str(queue_dir / "QUEUE_SNAPSHOT.json"),
        "ordering_plan": str(queue_dir / "ORDERING_PLAN.json")
    })
    write_manifest(run_dir, manifest)
    write_text(run_dir / "RUN_SUMMARY.md", render_operator_summary(results))
    
    print(f"Open PRs: {len(results)}")
    print(f"Artifacts: {run_dir}")
    return 0

def pr_plan(args: argparse.Namespace) -> int:
    repo_root = Path.cwd()
    active_run_id = getattr(args, "run_id", None) or run_id()
    run_dir, _, pr_root = build_run_paths(args.out_dir, active_run_id)
    policy = load_effective_policy(repo_root, explicit_path=getattr(args, "policy", None))
    client = GitHubClient(repo=getattr(args, "repo", None), repo_root=repo_root, policy=policy)
    repo_slug = client.resolve_repo_slug()
    raw, threads, pr, check_payload = _load_pr_context(client=client, pr_id=int(args.id))
    pr_dir = pr_dir_for(pr_root, pr.pr_id)
    validation = ValidationReport(
        status=ValidationStatus.NOT_EXECUTED,
        required_for_merge_ready=bool(policy.get("validation", {}).get("require_local_validation_for_merge_ready", True)),
        steps=[],
        attempts=0,
        remediation_applied=False,
    )
    result = build_plan_result(active_run_id=active_run_id, pr=pr, threads=threads, check_payload=check_payload, validation_report=validation, policy=policy)
    explain = json.loads(result.artifacts["explain"])
    write_json(pr_dir / "INTAKE.json", {"meta": artifact_meta(repo_root=repo_root, repo_slug=repo_slug, run_identifier=active_run_id, pr_head_sha=pr.head_sha, base_sha=pr.base_sha).to_dict(), "pr": pr.to_dict()})
    write_json(pr_dir / "REVIEW_THREADS.json", {"threads": [thread.to_dict() for thread in threads]})
    write_json(pr_dir / "PLAN.json", result.to_dict())
    write_json(pr_dir / "EXPLAIN.json", explain)
    write_pr_state_artifact(pr_dir, result)
    write_json(run_dir / "POLICY_EFFECTIVE.json", policy_artifact_payload(policy))
    print(f"Plan artifacts: {pr_dir}")
    return 0

def remediate_ci_failure(worktree_path: Path, validation_report: ValidationReport, log: Callable, timeout_seconds: int = 300) -> bool:
    failed_steps = [s for s in validation_report.steps if s.status == "failed"]
    if not failed_steps:
        return False
        
    step = failed_steps[0]
    log(f"Engaging agentic remediation for step '{step.name}'...")
    
    error_output = (step.stderr or step.stdout or "No output available")[-6000:]
    
    prompt = f"""
You are an expert developer fixing a CI failure in the dopemux-mvp workspace.
The following command failed in this worktree: {step.command}

Output/Error:
```
{error_output}
```

Please diagnose the issue and FIX IT. You are running in YOLO mode with full tool access.

CRITICAL: You MUST follow the ci-remediation-specialist runbook:
1. REPRODUCE the failure locally first by running the command `{step.command}`.
2. USE AUTO-FIXERS if applicable (e.g., ruff check --fix).
3. APPLY a minimal surgical fix if reproduction succeeds.
4. VERIFY that your fix makes `{step.command}` pass.

Identify the root cause, modify the necessary files, and ensure the command passes.
"""

    log(f"Launching Gemini CLI agent in YOLO mode (worktree: {worktree_path.name})...")

    try:
        cmd = _gemini_ci_remediation_command(prompt)
        with _isolated_gemini_home_env() as gemini_env:
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                cwd=worktree_path,
                env=gemini_env,
                bufsize=1, # Line buffered
                universal_newlines=True,
            )
            
            # Stream output to log in real-time
            if process.stdout:
                for line in iter(process.stdout.readline, ""):
                    clean_line = line.strip()
                    if clean_line:
                        log(f"[gemini] {clean_line}")
                        
                        # Proactive quota detection
                        lowered = clean_line.lower()
                        if any(x in lowered for x in ["quota", "rate limit", "429", "exhausted"]):
                            log("CRITICAL: API QUOTA EXHAUSTED. GEMINI REMEDIATION BLOCKED.", "ERROR")
                    
            process.wait(timeout=timeout_seconds)
        
    except subprocess.TimeoutExpired:
        process.kill()
        log("Gemini agent timed out.", "ERROR")
        return False
    except Exception as e:
        log(f"Agentic remediation process crash: {e}", "ERROR")
        return False
        
    if process.returncode != 0:
        log(f"Agent finished with non-zero exit code ({process.returncode}).", "WARNING")
        return False
        
    log("Agentic remediation cycle complete.")
    return True


def reproduce_remote_required_check_failure(
    *,
    worktree_path: Path,
    commands_log: Path,
    policy: Dict[str, Any],
    check_payload: Dict[str, Any],
    log: Callable[[str, str], None],
) -> Tuple[Optional[str], Optional[ValidationReport]]:
    failed_required_checks = [
        str(name).strip()
        for name in check_payload.get("failed_required_checks", []) or []
        if str(name).strip()
    ]
    if not failed_required_checks:
        return None, None

    if not list(policy.get("remote_check_repro", {}).get("steps", [])):
        log(
            "Required GitHub checks are failing, but no remote-check reproduction mappings are configured.",
            "INFO",
        )
        return None, None

    timeout_seconds = int(
        policy.get("timeouts", {}).get("subprocess_seconds", 600) or 600
    )
    for check_name in failed_required_checks:
        step = _remote_check_repro_mapping(policy, check_name)
        if step is None:
            continue
        scope = str(step.get("scope", "repo"))
        if scope != "repo":
            log(
                f"Skipping remote-check reproduction for '{check_name}': unsupported scope '{scope}'.",
                "INFO",
            )
            return None, None
        command = [str(part) for part in step.get("command", []) if str(part)]
        if not command:
            log(
                f"Skipping remote-check reproduction for '{check_name}': empty command mapping.",
                "INFO",
            )
            return None, None

        log(f"Reproducing remote required check locally: {check_name}", "START")
        result = execute_or_dry_run(
            command,
            execute=True,
            cwd=worktree_path,
            commands_log=commands_log,
            timeout_seconds=timeout_seconds,
        )
        status = "passed" if result.returncode == 0 else "failed"
        report = ValidationReport(
            status=(
                ValidationStatus.PASSED
                if result.returncode == 0
                else ValidationStatus.FAILED
            ),
            required_for_merge_ready=True,
            steps=[
                ValidationStepResult(
                    name=check_name,
                    command=shell_join(command),
                    status=status,
                    returncode=result.returncode,
                    stdout=result.stdout,
                    stderr=result.stderr,
                )
            ],
            attempts=1,
            remediation_applied=False,
        )
        if report.passed:
            log(
                f"Remote required check '{check_name}' passed locally; no local reproduction found.",
                "INFO",
            )
        else:
            log(f"Remote required check '{check_name}' reproduced locally.", "ERROR")
        return check_name, report
    log(
        "Required GitHub checks are failing, but none of the failing check names have local reproduction mappings.",
        "INFO",
    )
    return None, None


def remediate_review_thread(
    *,
    worktree_path: Path,
    thread: ReviewThread,
    log: Callable,
    timeout_seconds: int = 600,
) -> bool:
    """Engage agentic remediation for a specific review thread."""
    comment = latest_comment(thread)
    if not comment:
        return False

    resolved_path = comment.path or getattr(thread, "path", "") or "unknown"
    resolved_line = comment.line
    if resolved_line is None:
        resolved_line = getattr(thread, "line", None)
    if resolved_line is None:
        resolved_line = getattr(thread, "original_line", None)
    if resolved_line is None:
        resolved_line = getattr(thread, "original_start_line", None)

    log(f"Engaging agentic remediation for thread {thread.id} in {resolved_path}...")

    prompt = f"""
You are an expert developer addressing review feedback in the dopemux-mvp workspace.
The following feedback was provided on file: `{resolved_path}` at line {resolved_line or 'unknown'}.

Feedback:
```
{comment.body}
```

Please address this feedback with a deterministic, minimal, and auditable remediation.

CRITICAL:
1. APPLY the smallest surgical fix that addresses the review comment.
2. LIMIT changes to `{resolved_path}` unless another file is strictly required to make the fix correct.
3. DO NOT introduce unrelated changes or refactors.
4. DO NOT use network access, install dependencies, or invoke external tools beyond what is strictly necessary to edit files and run a minimal local verification step.
5. VERIFY the fix with the narrowest relevant local check available for the changed file(s), then stop.

Modify the necessary files to satisfy the reviewer's request.
"""

    log(
        f"Launching Gemini CLI agent with constrained remediation instructions "
        f"(worktree: {worktree_path.name})..."
    )

    try:
        cmd = _gemini_ci_remediation_command(prompt)
        with _isolated_gemini_home_env() as gemini_env:
            # We explicitly set cwd to worktree_path as per user steering
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                cwd=worktree_path,
                env=gemini_env,
                bufsize=1,  # Line buffered
                universal_newlines=True,
            )

            if process.stdout:
                output_raw, _ = process.communicate(timeout=timeout_seconds)
                output = (
                    output_raw.decode("utf-8", errors="replace")
                    if isinstance(output_raw, bytes)
                    else output_raw
                )
                quota_detected = False
                for line in output.splitlines():
                    if any(
                        x in line.lower()
                        for x in ["quota", "rate limit", "429", "exhausted"]
                    ):
                        quota_detected = True
                    clean_line = line.strip()
                    if clean_line:
                        log(f"[gemini] {clean_line}")
                if quota_detected:
                    log("CRITICAL: API QUOTA EXHAUSTED.", "ERROR")
            else:
                process.wait(timeout=timeout_seconds)

    except subprocess.TimeoutExpired:
        process.kill()
        try:
            process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            log(
                "Process did not terminate cleanly after kill; continuing timeout handling.",
                "WARNING",
            )
        log("Gemini agent timed out.", "ERROR")
        return False
    except Exception as e:
        log(f"Agentic remediation process crash: {e}", "ERROR")
        return False

    if process.returncode != 0:
        log(
            f"Agent finished with non-zero exit code ({process.returncode}).", "WARNING"
        )
        return False

    log("Agentic remediation cycle complete for thread.")
    return True


def pr_apply(
    args: argparse.Namespace, progress_callback: Optional[Callable[[str, str], None]] = None
) -> PRResult:
    def log(msg: str, s_type: str = "INFO"):
        if progress_callback:
            progress_callback(msg, s_type)

    repo_root = Path.cwd()
    active_run_id = getattr(args, "run_id", None) or run_id()
    run_dir, _, pr_root = build_run_paths(args.out_dir, active_run_id)
    policy = load_effective_policy(
        repo_root, explicit_path=getattr(args, "policy", None)
    )
    client = GitHubClient(
        repo=getattr(args, "repo", None), repo_root=repo_root, policy=policy
    )
    repo_slug = client.resolve_repo_slug()

    log(f"Fetching PR #{args.id} subspace data...")
    raw, threads, pr, check_payload = _load_pr_context(client=client, pr_id=int(args.id))
    pr_dir = pr_dir_for(pr_root, pr.pr_id)
    commands_log = pr_dir / "COMMANDS_RUN.txt"
    write_json(
        pr_dir / "INTAKE.json",
        {
            "meta": artifact_meta(
                repo_root=repo_root,
                repo_slug=repo_slug,
                run_identifier=active_run_id,
                pr_head_sha=pr.head_sha,
                base_sha=pr.base_sha,
            ).to_dict(),
            "pr": pr.to_dict(),
        },
    )

    worktree_path: Optional[Path] = None
    branch: Optional[str] = None
    thread_dispositions = [
        decide_thread_disposition(
            thread, validation_green=pr.ci_status == "SUCCESS", policy=policy
        )
        for thread in threads
        if not thread.is_resolved
    ]

    execute = getattr(args, "execute", False)
    lock_path: Optional[Path] = None
    owns_lock = execute and not bool(getattr(args, "_queue_lock_held", False))
    if owns_lock:
        ok, lock_path, err = acquire_queue_lock(
            repo_root=repo_root, active_run_id=active_run_id
        )
        if not ok:
            raise RuntimeError(f"Unable to acquire queue lock: {err}")

    try:
        log("Initializing isolated worktree...")
        worktree_path, branch, err = prepare_worktree(
            repo_root=repo_root,
            pr_id=pr.pr_id,
            active_run_id=active_run_id,
            commands_log=commands_log,
            policy=policy,
        )
        if err:
            raise RuntimeError(f"Error preparing worktree: {err}")

        log("Checking worktree head OID...")
        matches, err = ensure_worktree_matches_pr_head(
            worktree_path=worktree_path,
            pr_id=pr.pr_id,
            head_ref=pr.head_ref,
            client=client,
            commands_log=commands_log,
            policy=policy,
        )
        if not matches:
            raise RuntimeError(f"Worktree head mismatch: {err}")

        validation = ValidationReport(
            status=ValidationStatus.NOT_EXECUTED,
            required_for_merge_ready=bool(
                policy.get("validation", {}).get(
                    "require_local_validation_for_merge_ready", True
                )
            ),
            steps=[],
            attempts=0,
            remediation_applied=False,
        )
        operator_state = ""
        conflict_state = (
            conflict_recovery_state(pr, policy)
            if has_conflicts(pr.mergeable, pr.merge_state_status)
            else ""
        )
        needs_thread_remediation = any(
            disposition.disposition
            in {
                ThreadDispositionType.IMPLEMENT,
                ThreadDispositionType.AGENTIC_FIX,
                ThreadDispositionType.DECLINE_WITH_RATIONALE,
                ThreadDispositionType.AUTO_RESOLVE_OUTDATED,
            }
            for disposition in thread_dispositions
        )
        if execute and needs_thread_remediation:
            gate_result = require_steward_remediation_gate(
                pr=pr,
                policy=policy,
                pr_dir=pr_dir,
            )
            if not gate_result.allowed:
                log(
                    f"Steward remediation gate denied thread remediation: {gate_result.reason_code}",
                    "ERROR",
                )
                return _steward_gate_blocked_result(
                    active_run_id=active_run_id,
                    pr=pr,
                    threads=threads,
                    check_payload=check_payload,
                    validation=validation,
                    policy=policy,
                    gate_result=gate_result,
                    pr_dir=pr_dir,
                )
        if conflict_state in {"manual_conflict_required", "semantic_conflict_blocked"}:
            analysis_path = pr_dir / "CONFLICT_ANALYSIS.md"
            write_text(
                analysis_path,
                build_conflict_analysis(
                    pr=pr,
                    worktree_path=worktree_path,
                    rebase_error="Conflict automation declined before rebase because the PR is not opted in for mechanical recovery.",
                    policy=policy,
                ),
            )
            result = build_plan_result(
                active_run_id=active_run_id,
                pr=pr,
                threads=threads,
                check_payload=check_payload,
                validation_report=validation,
                policy=policy,
            )
            result = _with_operator_state(
                result,
                conflict_state,
                detail=str(analysis_path),
            )
            write_pr_state_artifact(pr_dir, result)
            return result

        # Phase 1: Apply Thread Suggestions (Resolved Comments)
        log("Applying thread dispositions...")
        threads_by_id = {thread.id: thread for thread in threads}
        applied_threads = apply_thread_dispositions(
            dispositions=thread_dispositions,
            threads_by_id=threads_by_id,
            worktree_path=worktree_path,
            base_ref=pr.base_ref,
            execute=execute,
            commands_log=commands_log,
            repo_root=repo_root,
            policy=policy,
        )

        # Phase 1.5: Handle Agentic Thread Remediation
        final_applied_threads: List[ThreadDisposition] = []
        for d in applied_threads:
            if d.disposition == ThreadDispositionType.AGENTIC_FIX and execute:
                thread = threads_by_id[d.thread_id]
                success = remediate_review_thread(
                    worktree_path=worktree_path,
                    thread=thread,
                    log=log,
                )
                if success:
                    final_applied_threads.append(replace(d, applied=True))
                else:
                    final_applied_threads.append(
                        replace(
                            d,
                            applied=False,
                            reason=f"Agentic remediation failed: {d.reason}",
                        )
                    )
            else:
                final_applied_threads.append(d)
        applied_threads = final_applied_threads

        _implemented = sum(
            1
            for d in applied_threads
            if d.disposition
            in {ThreadDispositionType.IMPLEMENT, ThreadDispositionType.AGENTIC_FIX}
            and d.applied
        )
        _declined = sum(
            1
            for d in applied_threads
            if d.disposition == ThreadDispositionType.DECLINE_WITH_RATIONALE
        )
        _escalated = sum(
            1
            for d in applied_threads
            if d.disposition == ThreadDispositionType.ESCALATE
        )
        if _implemented or _declined or _escalated:
            log(
                f"Thread dispositions: {_implemented} implemented/agentic, {_declined} declined, {_escalated} escalated"
            )

        if any(
            d.applied
            for d in applied_threads
            if d.disposition
            in {ThreadDispositionType.IMPLEMENT, ThreadDispositionType.AGENTIC_FIX}
        ):
            log("Pushing applied suggestions/agentic fixes...")
            if stage_and_push_if_needed(
                worktree_path=worktree_path,
                head_ref=pr.head_ref,
                active_run_id=active_run_id,
                pr_id=pr.pr_id,
                execute=execute,
                commands_log=commands_log,
                policy=policy,
                log=log,
            ):
                _refresh_client_state(client, pr.pr_id)

        # Phase 2: Rebase on Base Branch
        log(f"Attempting rebase on {pr.base_ref}...")
        rebase_ok, rebase_diverged, rebase_error = attempt_rebase(pr_id=pr.pr_id, worktree_path=worktree_path, base_ref=pr.base_ref, head_ref=pr.head_ref, commands_log=commands_log, execute=execute, repo=getattr(args, "repo", None), policy=policy)
        if rebase_ok and rebase_diverged:
            log("Recovered via local rebase; pushing refreshed branch head...")
            push_ok, push_message = push_rebased_head(
                worktree_path=worktree_path,
                head_ref=pr.head_ref,
                commands_log=commands_log,
                execute=execute,
                policy=policy,
            )
            if not push_ok:
                raise RuntimeError(push_message)
            operator_state = "dirty_auto_recovered"
            _refresh_client_state(client, pr.pr_id)
        elif not rebase_ok:
            analysis_path = pr_dir / "CONFLICT_ANALYSIS.md"
            write_text(
                analysis_path,
                build_conflict_analysis(
                    pr=pr,
                    worktree_path=worktree_path,
                    rebase_error=rebase_error,
                    policy=policy,
                ),
            )
            if conflict_state == "eligible":
                if execute:
                    gate_result = require_steward_remediation_gate(
                        pr=pr,
                        policy=policy,
                        pr_dir=pr_dir,
                    )
                    if not gate_result.allowed:
                        log(
                            f"Steward remediation gate denied conflict remediation: {gate_result.reason_code}",
                            "ERROR",
                        )
                        return _steward_gate_blocked_result(
                            active_run_id=active_run_id,
                            pr=pr,
                            threads=threads,
                            check_payload=check_payload,
                            validation=validation,
                            policy=policy,
                            gate_result=gate_result,
                            pr_dir=pr_dir,
                        )
                log("Attempting automated mechanical conflict recovery...")
                recovered, recovery_state, _recovery_meta = auto_recover_rebase_conflicts(
                    pr=pr,
                    worktree_path=worktree_path,
                    head_ref=pr.head_ref,
                    rebase_error=rebase_error,
                    commands_log=commands_log,
                    execute=execute,
                    policy=policy,
                )
                if not recovered:
                    result = build_plan_result(
                        active_run_id=active_run_id,
                        pr=pr,
                        threads=threads,
                        check_payload=check_payload,
                        validation_report=validation,
                        policy=policy,
                    )
                    result = _with_operator_state(
                        result,
                        recovery_state,
                        detail=str(analysis_path),
                    )
                    write_pr_state_artifact(pr_dir, result)
                    return result
                operator_state = recovery_state
                _refresh_client_state(client, pr.pr_id)
            else:
                result = build_plan_result(
                    active_run_id=active_run_id,
                    pr=pr,
                    threads=threads,
                    check_payload=check_payload,
                    validation_report=validation,
                    policy=policy,
                )
                result = _with_operator_state(
                    result,
                    "manual_conflict_required",
                    detail=str(analysis_path),
                )
                write_pr_state_artifact(pr_dir, result)
                return result

        # Phase 3: Validation
        log("Running validation suite...", "START")
        validation = run_validation(
            repo_root=repo_root,
            worktree_path=worktree_path,
            policy=policy,
            execute=execute,
            commands_log=commands_log,
            pr_id=pr.pr_id,
            head_sha=pr.head_sha,
            base_sha=pr.base_sha,
            policy_fingerprint=policy_fingerprint(policy),
            lifecycle_state=(
                pr.lifecycle_state.value
                if hasattr(pr.lifecycle_state, "value")
                else str(pr.lifecycle_state)
            ),
            progress_callback=progress_callback
        )
        
        if not validation.passed and execute:
            gate_result = require_steward_remediation_gate(
                pr=pr,
                policy=policy,
                pr_dir=pr_dir,
            )
            if not gate_result.allowed:
                log(
                    f"Steward remediation gate denied CI remediation: {gate_result.reason_code}",
                    "ERROR",
                )
            else:
                log("Validation failed, attempting AI remediation...")
                if remediate_ci_failure(worktree_path, validation, log):
                    log("Re-running validation suite after AI fix...", "START")
                    validation = run_validation(
                        repo_root=repo_root,
                        worktree_path=worktree_path,
                        policy=policy,
                        execute=execute,
                        commands_log=commands_log,
                        pr_id=pr.pr_id,
                        head_sha=pr.head_sha,
                        base_sha=pr.base_sha,
                        policy_fingerprint=policy_fingerprint(policy),
                        lifecycle_state=(
                            pr.lifecycle_state.value
                            if hasattr(pr.lifecycle_state, "value")
                            else str(pr.lifecycle_state)
                        ),
                        progress_callback=progress_callback
                    )
                    if validation.passed:
                        log("Committing AI remediation fix...")
                        if stage_and_push_if_needed(worktree_path=worktree_path, head_ref=pr.head_ref, active_run_id=active_run_id, pr_id=pr.pr_id, execute=execute, commands_log=commands_log, policy=policy, log=log):
                            _refresh_client_state(client, pr.pr_id)
        if validation.passed:
            log("Validation PASSED", "SUCCESS")
        else:
            log("Validation FAILED", "ERROR")

        _refresh_client_state(client, pr.pr_id)
        raw, threads, refreshed_pr, refreshed_checks = _load_pr_context(
            client=client, pr_id=pr.pr_id
        )
        if validation.passed and execute:
            reproduced_check, remote_validation = reproduce_remote_required_check_failure(
                worktree_path=worktree_path,
                commands_log=commands_log,
                policy=policy,
                check_payload=refreshed_checks,
                log=log,
            )
            if remote_validation is not None and not remote_validation.passed:
                gate_result = require_steward_remediation_gate(
                    pr=pr,
                    policy=policy,
                    pr_dir=pr_dir,
                )
                if not gate_result.allowed:
                    log(
                        f"Steward remediation gate denied remote-check remediation: {gate_result.reason_code}",
                        "ERROR",
                    )
                else:
                    log(
                        f"Remote required check '{reproduced_check}' failed locally; attempting AI remediation..."
                    )
                if gate_result.allowed and remediate_ci_failure(worktree_path, remote_validation, log):
                    reproduced_check, remote_validation = reproduce_remote_required_check_failure(
                        worktree_path=worktree_path,
                        commands_log=commands_log,
                        policy=policy,
                        check_payload=refreshed_checks,
                        log=log,
                    )
                    if remote_validation is not None and remote_validation.passed:
                        log("Remote-check remediation passed locally; re-running validation suite...", "START")
                        validation = run_validation(
                            repo_root=repo_root,
                            worktree_path=worktree_path,
                            policy=policy,
                            execute=execute,
                            commands_log=commands_log,
                            pr_id=pr.pr_id,
                            head_sha=pr.head_sha,
                            base_sha=pr.base_sha,
                            policy_fingerprint=policy_fingerprint(policy),
                            lifecycle_state=(
                                pr.lifecycle_state.value
                                if hasattr(pr.lifecycle_state, "value")
                                else str(pr.lifecycle_state)
                            ),
                            progress_callback=progress_callback
                        )
                        if validation.passed:
                            log("Committing remote-check remediation fix...")
                            if stage_and_push_if_needed(worktree_path=worktree_path, head_ref=pr.head_ref, active_run_id=active_run_id, pr_id=pr.pr_id, execute=execute, commands_log=commands_log, policy=policy, log=log):
                                _refresh_client_state(client, pr.pr_id)
                                raw, threads, refreshed_pr, refreshed_checks = _load_pr_context(
                                    client=client, pr_id=pr.pr_id
                                )
                        else:
                            log("Full validation still failed after remote-check remediation.", "ERROR")

        threads_resolved_locally = _resolve_applied_threads_after_validation(
            applied_threads=applied_threads,
            validation=validation,
            execute=execute,
            commands_log=commands_log,
            repo_root=repo_root,
            policy=policy,
        )
        if (
            validation.passed
            and execute
            and _applied_threads_resolved_locally(applied_threads)
            and not threads_resolved_locally
        ):
            log(
                "Thread resolution did not complete; active thread blockers remain authoritative.",
                "ERROR",
            )

        result = build_plan_result(
            active_run_id=active_run_id,
            pr=refreshed_pr,
            threads=threads,
            check_payload=refreshed_checks,
            validation_report=validation,
            policy=policy,
            threads_resolved_locally=threads_resolved_locally,
        )
        if operator_state:
            result = _with_operator_state(result, operator_state)
        write_pr_state_artifact(pr_dir, result)
        return result
    finally:
        if execute:
            log("Cleaning up worktree...")
            if worktree_path and branch:
                cleanup_worktree(repo_root=repo_root, worktree_path=worktree_path, branch=branch, commands_log=commands_log, policy=policy)
            if owns_lock:
                release_queue_lock(lock_path)

def pr_merge(args: argparse.Namespace, progress_callback: Optional[Callable[[str, str], None]] = None) -> PRResult:
    def log(msg: str, s_type: str = "INFO"):
        if progress_callback:
            progress_callback(msg, s_type)
            
    repo_root = Path.cwd()
    active_run_id = getattr(args, "run_id", None) or run_id()
    _, _, pr_root = build_run_paths(args.out_dir, active_run_id)
    policy = load_effective_policy(repo_root, explicit_path=getattr(args, "policy", None))
    client = GitHubClient(repo=getattr(args, "repo", None), repo_root=repo_root, policy=policy)
    execute = getattr(args, "execute", False)
    owns_lock = execute and not bool(getattr(args, "_queue_lock_held", False))
    lock_path: Optional[Path] = None
    if owns_lock:
        ok, lock_path, err = acquire_queue_lock(
            repo_root=repo_root, active_run_id=active_run_id
        )
        if not ok:
            raise RuntimeError(f"Unable to acquire queue lock: {err}")

    try:
        if execute:
            log(f"Preparing merge readiness for PR #{args.id}...")
            apply_args = argparse.Namespace(
                **{**vars(args), "_queue_lock_held": True}
            )
            prepared_result = pr_apply(apply_args, progress_callback=progress_callback)
            return _merge_prepared_result(
                args=args,
                client=client,
                repo_root=repo_root,
                policy=policy,
                pr_root=pr_root,
                active_run_id=active_run_id,
                prepared_result=prepared_result,
                progress_callback=progress_callback,
            )

        log(f"Fetching final state for PR #{args.id}...")
        raw, threads, pr, check_payload = _load_pr_context(
            client=client, pr_id=int(args.id)
        )
        pr_dir = pr_dir_for(pr_root, pr.pr_id)
        validation = ValidationReport(
            status=ValidationStatus.NOT_EXECUTED,
            required_for_merge_ready=bool(
                policy.get("validation", {}).get(
                    "require_local_validation_for_merge_ready", True
                )
            ),
            steps=[],
            attempts=0,
            remediation_applied=False,
        )
        result = build_plan_result(
            active_run_id=active_run_id,
            pr=pr,
            threads=threads,
            check_payload=check_payload,
            validation_report=validation,
            policy=policy,
        )
        write_pr_state_artifact(pr_dir, result)
        return result
    finally:
        if owns_lock:
            release_queue_lock(lock_path)

def pr_approve(args: argparse.Namespace, progress_callback: Optional[Callable[[str, str], None]] = None) -> PRResult:
    def log(msg: str, s_type: str = "INFO"):
        if progress_callback:
            progress_callback(msg, s_type)
            
    repo_root = Path.cwd()
    active_run_id = getattr(args, "run_id", None) or run_id()
    run_dir, _, pr_root = build_run_paths(args.out_dir, active_run_id)
    policy = load_effective_policy(repo_root, explicit_path=getattr(args, "policy", None))
    client = GitHubClient(repo=getattr(args, "repo", None), repo_root=repo_root, policy=policy)
    
    raw = client.fetch_pr(int(args.id))
    author = (raw.get("author") or {}).get("login", "unknown")
    auth_user = client.get_authenticated_user()
    
    log(f"Approving PR #{args.id}...")
    
    execute = getattr(args, "execute", False)
    if execute:
        if author == auth_user:
            log(f"Skipping approval: {auth_user} is the PR author.", "WARNING")
        else:
            cmd = ["gh", "pr", "review", str(args.id), "--approve"]
            if getattr(args, "repo", None):
                cmd.extend(["--repo", args.repo])
                
            result = run_command(cmd, cwd=repo_root, timeout_seconds=30)
            if result.returncode == 0:
                log("PR approved successfully.", "SUCCESS")
                _refresh_client_state(client, int(args.id))
            else:
                log(f"Approval FAILED: {result.stderr.strip()}", "ERROR")
                raise RuntimeError(f"Approval failed: {result.stderr.strip()}")
            
    # Refresh state
    raw, threads, pr, check_payload = _load_pr_context(client=client, pr_id=int(args.id))
    pr_dir = pr_dir_for(pr_root, pr.pr_id)
    validation = ValidationReport(status=ValidationStatus.NOT_EXECUTED, required_for_merge_ready=bool(policy.get("validation", {}).get("require_local_validation_for_merge_ready", True)), steps=[], attempts=0, remediation_applied=False)
    result = build_plan_result(active_run_id=active_run_id, pr=pr, threads=threads, check_payload=check_payload, validation_report=validation, policy=policy)
    write_pr_state_artifact(pr_dir, result)
    return result

def pr_ready(args: argparse.Namespace, progress_callback: Optional[Callable[[str, str], None]] = None) -> PRResult:
    def log(msg: str, s_type: str = "INFO"):
        if progress_callback:
            progress_callback(msg, s_type)
            
    repo_root = Path.cwd()
    active_run_id = getattr(args, "run_id", None) or run_id()
    run_dir, _, pr_root = build_run_paths(args.out_dir, active_run_id)
    policy = load_effective_policy(repo_root, explicit_path=getattr(args, "policy", None))
    client = GitHubClient(repo=getattr(args, "repo", None), repo_root=repo_root, policy=policy)
    
    log(f"Marking PR #{args.id} as READY...")
    
    execute = getattr(args, "execute", False)
    if execute:
        if client.ready_pr(int(args.id)):
            log("PR marked as READY.", "SUCCESS")
            _refresh_client_state(client, int(args.id))
        else:
            log("Failed to mark PR as READY.", "ERROR")
            raise RuntimeError("gh pr ready failed")
            
    # Refresh state
    raw, threads, pr, check_payload = _load_pr_context(client=client, pr_id=int(args.id))
    pr_dir = pr_dir_for(pr_root, pr.pr_id)
    validation = ValidationReport(status=ValidationStatus.NOT_EXECUTED, required_for_merge_ready=bool(policy.get("validation", {}).get("require_local_validation_for_merge_ready", True)), steps=[], attempts=0, remediation_applied=False)
    result = build_plan_result(active_run_id=active_run_id, pr=pr, threads=threads, check_payload=check_payload, validation_report=validation, policy=policy)
    write_pr_state_artifact(pr_dir, result)
    return result

def _get_ops_engine(out_dir: Path) -> FlightDeckOpsEngine:
    from .ops_engine import FlightDeckOpsEngine
    ops_dir = out_dir / "ops"
    ops_dir.mkdir(parents=True, exist_ok=True)
    return FlightDeckOpsEngine(ops_dir)

def _derive_allowed_actions(result: PRResult, policy: Dict[str, Any]) -> List[str]:
    return allowed_actions_for_result(result)


def _should_handoff_prepared_result(result: PRResult, policy: Dict[str, Any]) -> bool:
    if "MERGE" in _derive_allowed_actions(result, policy):
        return True
    if result.merge_decision is None:
        return False
    if _state_value(result.merge_decision.action) == MergeActionType.BLOCKED.value:
        return False
    return (
        _state_value(result.lifecycle_state) == PRState.QUEUED_FOR_MERGE.value
        or str(result.artifacts.get("operator_state", "")) == "queued_for_merge"
    )


FINGERPRINT_MARKER = "<!-- bot:failure_fingerprint:"
ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
PYTEST_NODE_ID_RE = re.compile(r"\b(?:FAILED|ERROR)\s+((?:tests|src|services|ui-dashboard)/\S+::\S+)")
EXCEPTION_HEADER_RE = re.compile(
    r"^(AssertionError|[A-Za-z_][A-Za-z0-9_]*(?:Error|Exception|Failure|Warning))(?:\s*:\s*.*)?$"
)


@dataclass(frozen=True)
class RemoteFailureFingerprint:
    fingerprint: str
    check_name: str
    command: str
    evidence_summary: str
    evidence: RemoteCheckLogEvidence
    targeted_nodeid: Optional[str]


def _extract_pytest_nodeid(text: str) -> Optional[str]:
    match = re.search(r"FAILED\s+((?:tests|test)[^\s]+::[^\s]+)", text or "")
    if match:
        return match.group(1).strip()
    return None


def _pytest_lane_verification_command(targeted_nodeid: Optional[str]) -> Optional[str]:
    if not targeted_nodeid:
        return None
    file_path = targeted_nodeid.split("::", 1)[0].strip()
    if not file_path:
        return None
    return f"pytest {file_path} -q"

def _parse_fingerprint_from_body(body: str) -> Optional[str]:
    """Extracts the failure fingerprint from a PR body."""
    if not body:
        return None
    for line in body.splitlines():
        if FINGERPRINT_MARKER in line:
            parts = line.split(FINGERPRINT_MARKER)
            if len(parts) > 1:
                return parts[1].split("-->")[0].strip()
    return None


def _remote_check_repro_mapping(
    policy: Dict[str, Any], check_name: str
) -> Optional[Dict[str, Any]]:
    for step in policy.get("remote_check_repro", {}).get("steps", []) or []:
        if str(step.get("check_name") or "").strip() == check_name:
            return step
    return None


def _normalize_remote_failure_line(line: str) -> str:
    normalized = ANSI_ESCAPE_RE.sub("", line or "").strip()
    normalized = re.sub(r"\s+", " ", normalized)
    normalized = re.sub(r"\b\d+\.\d+s\b", "<duration>", normalized)
    normalized = re.sub(r"\bline \d+\b", "line <n>", normalized)
    normalized = re.sub(r":\d+:", ":<n>:", normalized)
    normalized = re.sub(r"\b0x[0-9a-fA-F]+\b", "0xADDR", normalized)
    return normalized.strip("[] ")


def _extract_remote_failure_signature(log_text: str) -> Optional[Tuple[str, str, str]]:
    for raw_line in (log_text or "").splitlines():
        clean_line = ANSI_ESCAPE_RE.sub("", raw_line or "").strip()
        match = PYTEST_NODE_ID_RE.search(clean_line)
        if match:
            node_id = match.group(1)
            return (
                "pytest_node",
                node_id,
                f"pytest failure {node_id}",
            )

    for raw_line in (log_text or "").splitlines():
        clean_line = _normalize_remote_failure_line(raw_line)
        if not clean_line:
            continue
        candidate = clean_line[2:].strip() if clean_line.startswith("E ") else clean_line
        if EXCEPTION_HEADER_RE.match(candidate):
            return (
                "exception_header",
                candidate,
                f"failure header {candidate[:160]}",
            )

    for raw_line in (log_text or "").splitlines():
        clean_line = _normalize_remote_failure_line(raw_line)
        if not clean_line:
            continue
        lowered = clean_line.lower()
        if (
            clean_line.startswith("FAILED ")
            or clean_line.startswith("ERROR ")
            or "assertionerror" in lowered
            or "exception" in lowered
            or "error:" in lowered
        ):
            return (
                "stable_line",
                clean_line[:200],
                f"failure line {clean_line[:160]}",
            )
    return None


def _extract_result_check_payload(result: PRResult) -> Dict[str, Any]:
    for finding in result.findings:
        if finding.finding_type == BlockerType.REQUIRED_CHECK_FAILED.value:
            return dict(finding.details or {})
    return {}


def _build_remote_failure_fingerprint(
    *,
    policy: Dict[str, Any],
    evidence: RemoteCheckLogEvidence,
) -> Optional[RemoteFailureFingerprint]:
    if not evidence.ok:
        return None
    mapping = _remote_check_repro_mapping(policy, evidence.check_name)
    if mapping is None:
        return None
    scope = str(mapping.get("scope", "repo") or "repo")
    command = [str(part) for part in mapping.get("command", []) if str(part)]
    if scope != "repo" or not command:
        return None
    signature = _extract_remote_failure_signature(evidence.log_text)
    if signature is None:
        return None
    signature_kind, signature_value, summary = signature
    fingerprint = fingerprint_payload(
        {
            "source": "remote_required_check",
            "check_name": evidence.check_name,
            "signature_kind": signature_kind,
            "signature_value": signature_value,
        }
    )
    return RemoteFailureFingerprint(
        fingerprint=fingerprint,
        check_name=evidence.check_name,
        command=shell_join(command),
        evidence_summary=summary,
        evidence=evidence,
        targeted_nodeid=_extract_pytest_nodeid(evidence.log_text),
    )


def _harvest_remote_failure_fingerprint(
    result: PRResult, client: GitHubClient
) -> Optional[RemoteFailureFingerprint]:
    check_payload = _extract_result_check_payload(result)
    blocker_types = [str(item) for item in check_payload.get("blocker_types", []) or []]
    if "required_check_failed" not in blocker_types:
        return None
    failed_entries = list(check_payload.get("failed_required_check_entries", []) or [])
    for check_entry in failed_entries:
        evidence = client.fetch_remote_check_log_evidence(check_entry)
        fingerprint = _build_remote_failure_fingerprint(
            policy=client.policy,
            evidence=evidence,
        )
        if fingerprint is not None:
            return fingerprint
    return None

def _emit_live_run_event(
    live_log_path: Optional[Path],
    *,
    level: str,
    scope: str,
    message: str,
    echo: bool = True,
) -> None:
    if live_log_path is not None:
        append_live_log(live_log_path, level=level, scope=scope, message=message)
    if echo:
        print(message)


def _create_global_fix_pr(
    fingerprint: str,
    failed_step: ValidationStepResult,
    client: GitHubClient,
    repo_root: Path,
    logger: Optional[Callable[[str, str, str], None]] = None,
    verification_command: Optional[str] = None,
    targeted_nodeid: Optional[str] = None,
) -> int:
    """Creates a global fix PR against the main branch."""
    import subprocess
    
    branch = f"global-ci-fix-{fingerprint[:8]}"
    path = Path("/tmp") / f"dopemux-global-fix-{fingerprint[:8]}"
    scope = f"global-fix:{fingerprint[:8]}"

    def _log(message: str, level: str = "INFO") -> None:
        if logger:
            logger(level, scope, message)
        else:
            print(message)
    
    _log(
        f"Creating global fix PR for fingerprint {fingerprint} on branch {branch} (worktree: {path})",
        "START",
    )
    
    # 1. Prepare worktree off main
    if path.exists():
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(path)],
            cwd=repo_root,
            capture_output=True,
            text=True,
        )
        if path.exists():
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
            _log(
                f"Removed stale global-fix path that was not an active git worktree: {path}",
                "WARNING",
            )
    subprocess.run(
        ["git", "branch", "-D", branch],
        cwd=repo_root,
        stderr=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
    )
    
    # Fetch latest main
    _log("Fetching latest origin/main for shared CI remediation.")
    subprocess.run(["git", "fetch", "origin", "main"], cwd=repo_root, check=True)
    subprocess.run(["git", "branch", branch, "origin/main"], cwd=repo_root, check=True)
    subprocess.run(["git", "worktree", "add", str(path), branch], cwd=repo_root, check=True)
    _log("Prepared global-fix worktree.", "SUCCESS")
    
    try:
        targeted_repro_command = failed_step.command
        full_verification_command = verification_command or failed_step.command
        lane_verification_command = _pytest_lane_verification_command(targeted_nodeid)
        if targeted_nodeid:
            targeted_repro_command = f"pytest {targeted_nodeid} -q"

        def _run_verification(command_text: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                shlex.split(command_text),
                cwd=path,
                capture_output=True,
                text=True,
                timeout=900,
            )

        # 2. Re-check the current main-based worktree before launching Gemini.
        # If the focused fingerprint already passes locally, the remote signal is stale.
        _log(
            f"Pre-checking focused remediation command before launching Gemini: {targeted_repro_command}",
            "START",
        )
        precheck_focused = _run_verification(targeted_repro_command)
        if precheck_focused.returncode == 0:
            _log("Focused remediation command already passes on current main.", "SUCCESS")
            if lane_verification_command and lane_verification_command != targeted_repro_command:
                _log(
                    f"Pre-checking fingerprint lane command before launching Gemini: {lane_verification_command}",
                    "START",
                )
                precheck_lane = _run_verification(lane_verification_command)
                if precheck_lane.returncode == 0:
                    _log(
                        "Focused remediation and lane verification already pass on current main; "
                        "treating the remote fingerprint as stale and skipping shared remediation.",
                        "WARNING",
                    )
                    return -2  # Stale fingerprint — distinct from -1 (failure)
                _log(
                    "Focused remediation passes, but the fingerprint lane still fails; continuing with shared remediation.",
                    "INFO",
                )
        else:
            _log("Focused remediation command still fails on current main; launching shared remediation.", "INFO")

        # 3. Invoke Gemini CLI to fix it
        error_output = (failed_step.stderr or failed_step.stdout or "No output available")[-6000:]
        targeted_instruction = ""
        if targeted_nodeid:
            targeted_instruction = (
                f"\nTARGETED FAILURE CONTRACT:\n"
                f"- The first authoritative failing test is `{targeted_nodeid}`.\n"
                f"- Reproduce and fix that exact failure first with `{targeted_repro_command}`.\n"
                f"- Do not run the full test suite or broaden scope to unrelated failures until `{targeted_nodeid}` passes.\n"
            )
        prompt = f"""
You are an expert developer fixing a widespread CI failure in the dopemux-mvp workspace.
This failure is blocking multiple PRs.
The original blocking command failed: {full_verification_command}
For this remediation attempt, your ONLY reproduction command is: {targeted_repro_command}

Output/Error:
```
{error_output}
```

Please diagnose the issue and FIX IT against the `main` branch. You are running in YOLO mode with full tool access.
CRITICAL: You MUST follow the ci-remediation-specialist runbook:
1. REPRODUCE the failure locally first by running the command `{targeted_repro_command}`.
2. USE AUTO-FIXERS if applicable (e.g., ruff check --fix).
3. APPLY a minimal surgical fix if reproduction succeeds.
4. VERIFY that your fix makes `{targeted_repro_command}` pass.
5. STOP after one focused remediation attempt. Do not keep exploring unrelated failures.

Identify the root cause, modify the necessary files, and verify your fix if possible.
Your goal for this agent run is to make `{targeted_repro_command}` pass.
Only edit files required for the original failure you reproduced.
{targeted_instruction}
"""
        _log("Launching Gemini CLI agent for GLOBAL FIX...", "START")
        cmd = _gemini_ci_remediation_command(prompt)
        with _isolated_gemini_home_env() as gemini_env:
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                cwd=path,
                env=gemini_env,
                bufsize=1,
                universal_newlines=True,
            )
            
            if process.stdout:
                for line in iter(process.stdout.readline, ""):
                    clean_line = line.strip()
                    if clean_line:
                        _log(f"[gemini] {clean_line}")
                        if any(x in clean_line.lower() for x in ["quota", "rate limit", "429", "exhausted"]):
                            _log("CRITICAL: API QUOTA EXHAUSTED. GLOBAL FIX BLOCKED.", "ERROR")
            process.wait(timeout=900)
        _log(f"Gemini global-fix process exited with code {process.returncode}.")
        
        if process.returncode != 0:
            _log("Global fix agent failed to complete successfully.", "ERROR")
            return -1

        _log(f"Verifying focused remediation command: {targeted_repro_command}", "START")
        focused_verify_result = _run_verification(targeted_repro_command)
        if focused_verify_result.returncode != 0:
            verify_tail = (focused_verify_result.stderr or focused_verify_result.stdout or "No output available")[-1200:]
            _log(
                "Focused global fix verification failed; aborting shared remediation without commit. "
                f"Verification command: {targeted_repro_command}\n{verify_tail}",
                "ERROR",
            )
            return -1
        _log("Focused global fix verification passed.", "SUCCESS")

        if lane_verification_command and lane_verification_command != targeted_repro_command:
            _log(f"Verifying fingerprint lane command: {lane_verification_command}", "START")
            verify_result = _run_verification(lane_verification_command)
            if verify_result.returncode != 0:
                verify_tail = (verify_result.stderr or verify_result.stdout or "No output available")[-1200:]
                _log(
                    "Lane verification failed; aborting shared remediation without commit. "
                    f"Verification command: {lane_verification_command}\n{verify_tail}",
                    "ERROR",
                )
                return -1
            _log("Lane verification passed for the fingerprinted failure family.", "SUCCESS")
        else:
            _log("Focused remediation command is already the narrowest fingerprint lane.", "SUCCESS")

        if full_verification_command != targeted_repro_command:
            _log(
                f"Deferring broad command verification to downstream CI after shared-fix PR creation: {full_verification_command}",
                "INFO",
            )
            
        # 3. Commit and push
        status = subprocess.run(["git", "status", "--porcelain"], cwd=path, capture_output=True, text=True)
        if not status.stdout.strip():
            _log("Global fix agent made no changes.", "WARNING")
            return -1
            
        _log("Committing and pushing global CI remediation patch.", "START")
        subprocess.run(["git", "add", "-A"], cwd=path, check=True)
        subprocess.run(["git", "commit", "-m", f"fix: global CI remediation for {failed_step.name}\n\nAutomated fix generated by Dopemux."], cwd=path, check=True)
        subprocess.run(["git", "push", "-u", "origin", branch], cwd=path, check=True)
        _log("Global fix branch pushed successfully.", "SUCCESS")
        
        # 4. Create PR
        pr_body = (
            f"Automated CI fix for a recurring failure.\n\n"
            f"This PR was generated to address a widespread CI failure blocking the queue.\n\n"
            f"Failure Fingerprint: `{fingerprint}`\n\n"
            f"<!-- bot:failure_fingerprint:{fingerprint} -->"
        )
        
        create_cmd = [
            "gh", "pr", "create",
            "--title", f"fix: Global CI Remediation ({fingerprint[:8]})",
            "--body", pr_body,
            "--label", "global-ci-fix",
            "--head", branch,
            "--base", "main"
        ]
        if client.repo:
            create_cmd.extend(["--repo", client.repo])

        _log("Creating global fix PR on GitHub.", "START")
        pr_result = subprocess.run(create_cmd, cwd=path, capture_output=True, text=True)
        if pr_result.returncode != 0:
            # Retry without label if the label doesn't exist in the repo
            if "label" in pr_result.stderr.lower() and "not found" in pr_result.stderr.lower():
                _log("Label 'global-ci-fix' not found; retrying PR creation without label.", "WARNING")
                create_cmd_no_label = [
                    arg for i, arg in enumerate(create_cmd)
                    if not (arg == "--label" or (i > 0 and create_cmd[i - 1] == "--label"))
                ]
                pr_result = subprocess.run(create_cmd_no_label, cwd=path, capture_output=True, text=True)
            if pr_result.returncode != 0:
                _log(f"Failed to create PR: {pr_result.stderr.strip()}", "ERROR")
                return -1

        # Extract PR number from URL returned by gh pr create
        url = pr_result.stdout.strip()
        pr_num = int(url.split("/")[-1])
        _log(f"Successfully created global fix PR #{pr_num}", "SUCCESS")
        return pr_num
        
    except subprocess.TimeoutExpired:
        _log("Global fix agent timed out before producing a verified fix.", "ERROR")
        return -1
    except Exception as e:
        _log(f"Error creating global fix: {e}", "ERROR")
        return -1
    finally:
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(path)],
            cwd=repo_root,
            capture_output=True,
            text=True,
        )
        if path.exists():
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
        _log("Cleaned up global-fix worktree.")

def _handle_global_ci_blockers(
    results: List[PRResult],
    client: GitHubClient,
    worktree_dir: Path,
    seen_stale_fingerprints: Optional[set] = None,
    logger: Optional[Callable[[str, str, str], None]] = None,
) -> Dict[int, int]:
    """
    Identifies PRs blocked by the same CI failure and manages global fix PRs.
    Returns a dict mapping pr_id -> fix_pr_number for all PRs that should be
    blocked pending a global fix. Does NOT mutate any PRResult instances.
    """
    blocked_map: Dict[int, int] = {}
    def _log(message: str, level: str = "INFO") -> None:
        if logger:
            logger(level, "queue", message)
        else:
            print(message)

    # 1. Find existing global fix PRs and map them by fingerprint
    existing_fix_prs = client.find_global_fix_prs()
    fingerprint_to_pr_map: Dict[str, int] = {}
    for pr in existing_fix_prs:
        fingerprint = _parse_fingerprint_from_body(pr.get("body", ""))
        if fingerprint:
            fingerprint_to_pr_map[fingerprint] = pr["number"]

    # 2. Group failing PRs by either a local validation fingerprint or a harvested
    # remote required-check fingerprint. Local evidence remains authoritative.
    failing_prs_by_fingerprint: Dict[str, List[Tuple[PRResult, ValidationStepResult]]] = defaultdict(list)
    remote_group_metadata: Dict[str, RemoteFailureFingerprint] = {}
    for r in results:
        allowed = allowed_actions_for_result(r)
        if "APPLY_FIX" not in allowed:
            continue
        if r.validation_report and r.validation_report.failure_fingerprint:
            failed_step = r.validation_report.failing_step
            if failed_step is not None:
                failing_prs_by_fingerprint[
                    r.validation_report.failure_fingerprint
                ].append((r, failed_step))
            continue
        remote_failure = _harvest_remote_failure_fingerprint(r, client)
        if remote_failure is None:
            continue
        failed_step = ValidationStepResult(
            name=remote_failure.check_name,
            command=remote_failure.command,
            status="failed",
            returncode=1,
            stdout="",
            stderr=_sanitize_for_prompt(
                (
                    f"{remote_failure.evidence_summary}\n\n"
                    + (remote_failure.evidence.log_text or "")[-6000:]
                ).strip(),
                max_length=8000,
            ),
        )
        failing_prs_by_fingerprint[remote_failure.fingerprint].append((r, failed_step))
        remote_group_metadata.setdefault(remote_failure.fingerprint, remote_failure)

    # 3. Process groups to identify and act on global blockers
    for fingerprint, blocked_prs in failing_prs_by_fingerprint.items():
        if len(blocked_prs) <= 1:
            continue  # Not a global blocker

        if seen_stale_fingerprints is not None and fingerprint in seen_stale_fingerprints:
            _log(f"Fingerprint {fingerprint[:8]} previously confirmed stale; skipping.", "INFO")
            continue

        if fingerprint in fingerprint_to_pr_map:
            # A global fix PR already exists. Record all grouped PRs as blocked.
            pr_number = fingerprint_to_pr_map[fingerprint]
            _log(
                f"Found existing global fix PR #{pr_number} for fingerprint {fingerprint} affecting {len(blocked_prs)} PRs."
            )
            for r, _failed_step in blocked_prs:
                blocked_map[r.pr_state.pr_id] = pr_number
        else:
            if "steward_gate" in client.policy and not global_fix_prs_allowed(client.policy):
                _log(
                    f"Global CI blocker fingerprint {fingerprint} requires supervisor; "
                    "shared global-fix PR creation is disabled by steward_gate policy.",
                    "WARNING",
                )
                continue
            # New global blocker. Create a global fix PR.
            _log(
                f"New global CI blocker detected for fingerprint {fingerprint}; triggering shared remediation for {len(blocked_prs)} PRs.",
                "START",
            )
            failed_step = blocked_prs[0][1]
            if failed_step:
                remote_metadata = remote_group_metadata.get(fingerprint)
                new_pr_number = _create_global_fix_pr(
                    fingerprint,
                    failed_step,
                    client,
                    worktree_dir,
                    logger=logger,
                    verification_command=(
                        remote_metadata.command if remote_metadata is not None else None
                    ),
                    targeted_nodeid=(
                        remote_metadata.targeted_nodeid if remote_metadata is not None else None
                    ),
                )
                if new_pr_number > 0:
                    for r, _failed_step in blocked_prs:
                        blocked_map[r.pr_state.pr_id] = new_pr_number
                elif new_pr_number == -2:
                    _log(
                        f"Remote CI fingerprint {fingerprint} is stale (tests already pass on main); "
                        "skipping shared remediation.",
                        "INFO",
                    )
                    if seen_stale_fingerprints is not None:
                        seen_stale_fingerprints.add(fingerprint)
                else:
                    _log(
                        f"Global fix creation failed for fingerprint {fingerprint}; "
                        "continuing with per-PR remediation.",
                        "WARNING",
                    )

    return blocked_map


def _ignite_speculative_train(
    results: List[PRResult],
    client: GitHubClient,
    repo_root: Path,
    active_run_id: str,
    commands_log: Path,
    policy: Dict[str, Any],
    execute: bool
) -> Tuple[List[int], List[int]]:
    """
    Attempts to rebase a chain of READY PRs onto each other speculatively.
    Only LOW-risk strategies are executed in the train; HIGH-risk strategies
    are deferred to the per-PR closed-loop processing path.
    Returns (merged_ids, queued_ids).
    """
    # 1. Identify READY PRs with green CI and no blockers
    train_candidates = [
        r for r in results
        if r.lifecycle_state in (PRState.MERGE_READY.value, PRState.QUEUED_FOR_MERGE.value)
        and r.pr_state.ci_status == "SUCCESS"
        and r.pr_state.active_unresolved_threads == 0
    ]

    if len(train_candidates) < 2:
        return [], []

    # 2. Assign strategies and filter to train-eligible ones
    assignments: Dict[int, StrategyAssignment] = {}
    for r in train_candidates:
        assignments[r.pr_state.pr_id] = select_strategy(r, policy)

    eligible = [
        r for r in train_candidates
        if assignments[r.pr_state.pr_id].strategy_id in TRAIN_ELIGIBLE_STRATEGIES
    ]

    # Log deferred PRs
    deferred = [
        r for r in train_candidates
        if assignments[r.pr_state.pr_id].strategy_id not in TRAIN_ELIGIBLE_STRATEGIES
    ]
    for r in deferred:
        a = assignments[r.pr_state.pr_id]
        print(f"  ⏭️  PR #{r.pr_state.pr_id} deferred from train (strategy: {a.strategy_id} — {a.rationale})")

    if len(eligible) < 2:
        return [], []

    # 3. Sort by strategy execution order (simplest first); ties keep queue order
    eligible.sort(
        key=lambda r: STRATEGY_EXECUTION_ORDER.get(
            assignments[r.pr_state.pr_id].strategy_id, 99
        )
    )
    # A stacked PR waits for the PR it is based on, so it cannot merge first.
    waiting, eligible = eligible, []
    while waiting:
        heads = {r.pr_state.head_ref for r in waiting}
        free = next(
            (
                i
                for i, r in enumerate(waiting)
                if r.pr_state.base_ref not in heads - {r.pr_state.head_ref}
            ),
            0,  # a cycle: take the next one rather than loop forever
        )
        eligible.append(waiting.pop(free))

    print(f"\n🚂 IGNITING SPECULATIVE REBASE TRAIN ({len(eligible)} PRs, {len(deferred)} deferred)...")

    merged_ids = []
    queued_ids = []
    current_base = "origin/main"

    for i, result in enumerate(eligible):
        pr = result.pr_state
        assignment = assignments[pr.pr_id]
        print(f"  [Train {i+1}] PR #{pr.pr_id} (strategy: {assignment.strategy_id})...")

        worktree_path, branch, err = prepare_worktree(repo_root, pr.pr_id, active_run_id, commands_log, policy)
        if err:
            print(f"    ❌ Worktree preparation failed: {err}")
            break

        try:
            ok, msg = attempt_speculative_rebase(
                worktree_path=worktree_path,
                onto_ref=current_base,
                commands_log=commands_log,
                execute=execute,
                policy=policy
            )

            if not ok:
                print(f"    ❌ Speculative rebase failed: {msg}")
                continue

            if execute:
                push_ok, push_msg = push_rebased_head(
                    worktree_path=worktree_path,
                    head_ref=pr.head_ref,
                    commands_log=commands_log,
                    execute=True,
                    policy=policy
                )
                if not push_ok:
                    print(f"    ❌ Push failed: {push_msg}")
                    continue

                merge_cmd = ["gh", "pr", "merge", str(pr.pr_id), "--auto", "--rebase", "--delete-branch"]
                if client.repo:
                    merge_cmd.extend(["--repo", client.repo])

                merge_res = execute_or_dry_run(merge_cmd, execute=True, cwd=repo_root, commands_log=commands_log)
                if merge_res.returncode == 0:
                    print(f"    ✅ {assignment.strategy_id}: rebase & auto-merge triggered.")
                    queued_ids.append(pr.pr_id)
                else:
                    print(f"    ⚠️ Auto-merge trigger failed: {merge_res.stderr}")
            else:
                print(f"    (Dry-run) Would rebase and trigger auto-merge.")
                queued_ids.append(pr.pr_id)

        finally:
            cleanup_worktree(repo_root, worktree_path, branch, commands_log, policy)

    return merged_ids, queued_ids


def _queue_drain_progress(
    pr_id: int, *, live_log_path: Optional[Path]
) -> Callable[[str, str], None]:
    """Print progress to stdout and persist it to the run live log."""
    def _cb(msg: str, step_type: str = "INFO") -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        print(f"[{ts}] PR #{pr_id} [{step_type}] {msg}")
        if live_log_path is not None:
            append_live_log(
                live_log_path,
                level=step_type,
                scope=f"pr:{pr_id}",
                message=msg,
            )
    return _cb


def queue_drain(args: argparse.Namespace) -> int:
    from .closed_loop_engine import ClosedLoopEngine
    repo_root = Path.cwd()
    active_run_id = getattr(args, "run_id", None) or run_id()
    args.run_id = active_run_id
    run_dir, queue_dir, pr_root = build_run_paths(args.out_dir, active_run_id)
    live_log_path = run_dir / "LIVE_LOG.txt"
    policy = load_effective_policy(repo_root, explicit_path=getattr(args, "policy", None))
    client = GitHubClient(repo=getattr(args, "repo", None), repo_root=repo_root, policy=policy)
    repo_slug = client.resolve_repo_slug()
    ops = _get_ops_engine(run_dir)
    closed_loop = ClosedLoopEngine(ops, STRATEGY_LIBRARY)

    def log_queue(message: str, level: str = "INFO") -> None:
        _emit_live_run_event(
            live_log_path,
            level=level,
            scope="queue",
            message=message,
        )
    
    execute = getattr(args, "execute", False)
    lock_path: Optional[Path] = None
    log_queue(f"Queue drain starting (run_id={active_run_id}, execute={execute}).", "START")
    if execute:
        ok, lock_path, err = acquire_queue_lock(repo_root=repo_root, active_run_id=active_run_id)
        if not ok:
            log_queue(f"Unable to acquire queue lock: {err}", "ERROR")
            return 1
        log_queue("Acquired queue lock.", "SUCCESS")
            
    try:
        max_passes = int(getattr(args, "max_passes", 3))
        max_prs = int(getattr(args, "max_prs", 0) or 0)
        processed_ids = set()
        merged_ids = set()
        queued_ids = set()
        failed_remediation_ids: set = set()  # Accumulates across passes; stuck PRs aren't retried
        no_progress_ids: set = set()  # PRs where tactic ran but state didn't advance
        global_fix_blocked: Dict[int, int] = {}  # pr_id -> fix_pr_number; persists across passes
        seen_stale_fingerprints: set = set()   # persists across passes
        limit_reached = False

        for pass_idx in range(max_passes):
            log_queue(f"Starting queue pass {pass_idx + 1}/{max_passes}.")
            results = queue_scan_internal(args, client, policy, active_run_id)
            if not results:
                log_queue("Queue scan returned no PRs.")
                break
            log_queue(f"Queue scan returned {len(results)} PRs.")

            pass_blocked = _handle_global_ci_blockers(
                results,
                client,
                repo_root,
                seen_stale_fingerprints=seen_stale_fingerprints,
                logger=lambda level, scope, message: _emit_live_run_event(
                    live_log_path,
                    level=level,
                    scope=scope,
                    message=message,
                ),
            )
            global_fix_blocked.update(pass_blocked)
            if pass_blocked:
                log_queue(
                    f"Global blockers active for PRs: {sorted(pass_blocked)}.",
                    "WARNING",
                )

            # Ignite speculative rebase train for READY PRs
            pass_commands_log = run_dir / f"PASS_{pass_idx + 1}_TRAIN_COMMANDS.txt"
            train_merged, train_queued = _ignite_speculative_train(
                results, client, repo_root, active_run_id, pass_commands_log, policy, execute
            )
            merged_ids.update(train_merged)
            queued_ids.update(train_queued)
            for result in results:
                if result.lifecycle_state == PRState.MERGED.value:
                    merged_ids.add(result.pr_state.pr_id)
                elif (
                    result.lifecycle_state == PRState.QUEUED_FOR_MERGE.value
                    or str(result.artifacts.get("operator_state", ""))
                    == "queued_for_merge"
                ):
                    queued_ids.add(result.pr_state.pr_id)

            active_results = [
                r
                for r in results
                if r.pr_state.pr_id not in merged_ids
                and r.pr_state.pr_id not in queued_ids
                and r.pr_state.pr_id not in failed_remediation_ids
                and r.pr_state.pr_id not in no_progress_ids
            ]
            if not active_results:
                log_queue("All PRs processed, merged, or queued.", "SUCCESS")
                break
            for result in active_results:
                if max_prs > 0 and len(processed_ids) >= max_prs:
                    log_queue(f"Reached max PR limit ({max_prs}); stopping queue drain.")
                    limit_reached = True
                    break
                pr_id = result.pr_state.pr_id
                
                fix_pr = global_fix_blocked.get(pr_id)
                if fix_pr:
                    log_queue(
                        f"PR #{pr_id}: blocked pending global fix PR #{fix_pr}; skipping remediation.",
                        "WARNING",
                    )
                    processed_ids.add(pr_id)
                    continue
                    
                processed_ids.add(pr_id)
                cb = _queue_drain_progress(pr_id, live_log_path=live_log_path)
                allowed = _derive_allowed_actions(result, policy)
                report = result.to_dict()
                report["allowed_actions"] = allowed
                trace = closed_loop.run_cycle(str(pr_id), report)
                pr_strategy = select_strategy(result, policy)
                trace.strategy_id = pr_strategy.strategy_id
                closed_loop.emit_trace_artifacts(trace, pr_dir_for(pr_root, pr_id) / "traces")
                tactic = trace.next_tactic
                cb(
                    f"{result.lifecycle_state} -> Tactic: {tactic} (Strategy: {pr_strategy.strategy_id})",
                    "TACTIC",
                )
                if tactic == "MERGE" and execute:
                    try:
                        merge_result = pr_merge(
                            argparse.Namespace(
                                **{**vars(args), "id": pr_id, "_queue_lock_held": True}
                            ), progress_callback=cb
                        )
                        if merge_result.lifecycle_state == PRState.MERGED.value or (
                            merge_result.merge_decision
                            and _state_value(merge_result.merge_decision.action)
                            in (MergeActionType.AUTO_MERGE_FALLBACK.value, MergeActionType.AUTO_MERGE_ENABLE.value)
                        ):
                            if merge_result.lifecycle_state == PRState.MERGED.value:
                                merged_ids.add(pr_id)
                            else:
                                queued_ids.add(pr_id)
                    except RuntimeError as e:
                        cb(f"Merge error: {e}", "ERROR")
                        failed_remediation_ids.add(pr_id)
                elif tactic == "APPLY_FIX" and execute:
                    try:
                        apply_result = pr_apply(
                            argparse.Namespace(
                                **{**vars(args), "id": pr_id, "_queue_lock_held": True}
                            ), progress_callback=cb
                        )
                        # Post-apply passive queued states still need merge handoff.
                        if _should_handoff_prepared_result(apply_result, policy):
                            merge_result = _merge_prepared_result(
                                args=argparse.Namespace(
                                    **{
                                        **vars(args),
                                        "id": pr_id,
                                        "_queue_lock_held": True,
                                        "execute": True,
                                    }
                                ),
                                client=client,
                                repo_root=repo_root,
                                policy=policy,
                                pr_root=pr_root,
                                active_run_id=active_run_id,
                                prepared_result=apply_result,
                                progress_callback=cb,
                            )
                            if merge_result.lifecycle_state == PRState.MERGED.value or (
                                merge_result.merge_decision
                                and _state_value(merge_result.merge_decision.action)
                                in (MergeActionType.AUTO_MERGE_FALLBACK.value, MergeActionType.AUTO_MERGE_ENABLE.value)
                            ):
                                if merge_result.lifecycle_state == PRState.MERGED.value:
                                    merged_ids.add(pr_id)
                                else:
                                    queued_ids.add(pr_id)
                        
                        # If validation still failed after fix, we don't add to merged_ids,
                        # so it will be re-scanned in next pass.
                        if not apply_result.validation_report or not apply_result.validation_report.passed:
                            cb("Fix attempt completed but validation still failing.", "WARNING")
                            failed_remediation_ids.add(pr_id)
                        elif pr_id not in merged_ids and pr_id not in queued_ids:
                            # Validation passed locally but PR wasn't handed off to merge;
                            # no point retrying in subsequent passes.
                            no_progress_ids.add(pr_id)
                            cb(
                                "Local validation passed but PR not merge-ready; skipping in future passes.",
                                "INFO",
                            )

                    except RuntimeError as e:
                        cb(f"Apply error: {e}", "ERROR")
                        failed_remediation_ids.add(pr_id)
                elif tactic == "READY" and execute:
                    try:
                        pr_ready(
                            argparse.Namespace(
                                **{**vars(args), "id": pr_id, "_queue_lock_held": True}
                            ), progress_callback=cb
                        )
                    except RuntimeError as e:
                        cb(f"Ready error: {e}", "ERROR")
                elif tactic == "APPROVE" and execute:
                    try:
                        pr_approve(
                            argparse.Namespace(
                                **{**vars(args), "id": pr_id, "_queue_lock_held": True}
                            ), progress_callback=cb
                        )
                    except RuntimeError as e:
                        cb(f"Approval error: {e}", "ERROR")
                elif tactic in ("DEFER", "REQUEST_CHANGES", "REQUEST_REVIEW"):
                    no_progress_ids.add(pr_id)
                # NOTE: In dry-run, actionable tactics (APPLY_FIX/MERGE/APPROVE/READY) are intentionally
                # NOT added to no_progress_ids — they remain eligible for subsequent passes.
            log_queue(
                f"Completed queue pass {pass_idx + 1}/{max_passes} (processed={len(processed_ids)}, merged={len(merged_ids)}, queued={len(queued_ids)})."
            )
            if limit_reached:
                break
        
        # Write final run summary
        write_text(run_dir / "RUN_SUMMARY.md", render_operator_summary(results))
        
        log_queue(f"Run ID: {active_run_id}", "SUCCESS")
        log_queue(f"Processed PRs: {len(processed_ids)}", "SUCCESS")
        log_queue(f"Merged: {len(merged_ids)}", "SUCCESS")
        log_queue(f"Queued: {len(queued_ids)}", "SUCCESS")
        log_queue(f"Artifacts: {run_dir}", "SUCCESS")
        return 0
    finally:
        if execute:
            release_queue_lock(lock_path)
            log_queue("Released queue lock.")

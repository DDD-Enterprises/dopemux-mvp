#!/usr/bin/env python3
"""Deterministic offline change-contract preflight (evidence economy).

No network, no model calls, no file mutation.

Exit codes:
  0 — PASS
  1 — FAIL (contract violations)
  2 — usage / environment error
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable, Optional

REPO_ROOT = Path(__file__).resolve().parents[2]

LANE_RANK = {"L0": 0, "L1": 1, "L2": 2, "L3": 3}

# One safe path segment: must start alphanumeric, so '.', '..', empty and
# '/'-bearing segments can never match (no traversal into L0 proof lanes).
_SAFE_SEG = r"[A-Za-z0-9][A-Za-z0-9._-]*"
# L0 proof artifact types: text evidence (txt/json/md) or the PROOF.json
# signature, under safe segments only. Scripts, binaries, YAML, dotfiles and
# anything else under proof/ fall through to the L2 default.
_PROOF_L0_ARTIFACT = rf"(?:{_SAFE_SEG}/)*(?:{_SAFE_SEG}\.(?:txt|json|md)|PROOF\.json\.sig)"

# Higher-priority patterns first. First match wins for a path.
# Checked-in deterministic mapping — update deliberately.
_PATH_RULES: list[tuple[str, re.Pattern[str]]] = [
    # L3 — red lane
    # Secret files incl. dotted variants (.env.production, secrets.yaml, credentials.json).
    ("L3", re.compile(r"(^|/)(\.env|secrets?|credentials?)(\.[^/]*)?(/|$)", re.I)),
    ("L3", re.compile(r"(^|/)(sign_local_audit_proof|local_audit_acceptance|embedded-audit-allowed-signers)")),
    ("L3", re.compile(r"^config/audit/")),
    ("L3", re.compile(r"^\.github/workflows/")),
    ("L3", re.compile(r"^\.github/actions/")),
    # Auth-family code paths: an exact directory component (authz/, oauth/) or
    # a '_'/'-'-delimited token of the basename (auth_handler.py,
    # authentication.py, oauth2_client.py). Tokens inside longer directory
    # names (e.g. DR-...-PLAN-AUTH-2026/) deliberately do not match.
    ("L3", re.compile(r"(^|/)(auth|authn|authz|authentication|authorization|oauth2?)/", re.I)),
    ("L3", re.compile(
        r"(^|/)(?:[^/]*[_-])?(auth|authn|authz|authentication|authorization|oauth2?)(?:[_-][^/]*)?(?:\.[^/]*)?$",
        re.I,
    )),
    ("L3", re.compile(r"(^|/)(auth|oauth|permission|rbac|migrate|migration)s?(/|\.|$)", re.I)),
    ("L3", re.compile(r"(^|/)production(/|\.|$)", re.I)),
    # L2 — material / governance / audit tooling
    ("L2", re.compile(r"^AGENTS\.md$")),
    ("L2", re.compile(r"^RULES\.md$")),
    ("L2", re.compile(r"^docs/03-reference/governance/")),
    ("L2", re.compile(r"^docs/ops/(embedded-audit|pr-steward)\.md$")),
    ("L2", re.compile(r"^config/ai/model-routing")),
    ("L2", re.compile(r"^scripts/governance/")),
    ("L2", re.compile(r"^scripts/audit/")),
    ("L2", re.compile(r"^schemas/")),
    ("L2", re.compile(r"^\.pre-commit-config\.yaml$")),
    ("L2", re.compile(r"^tests/(governance|audit|pr_steward)/")),
    ("L2", re.compile(r"^(src|services)/")),
    ("L2", re.compile(r"^compose\.ya?ml$")),
    # L0 — deterministic metadata / proof packaging (text artifacts under safe
    # segments only; covers proof/<pkg>/... and proof/pr_merge/embedded-audit/pr-N/...)
    ("L0", re.compile(rf"^proof/{_SAFE_SEG}/{_PROOF_L0_ARTIFACT}$")),
    ("L0", re.compile(rf"^task-packets/(?:{_SAFE_SEG}/)*{_SAFE_SEG}\.(?:json|md)$")),
]

# Unmatched / uncertain paths escalate to L2 (require final independent audit).
# Do not silently treat unknown surfaces as L1 bounded.
_DEFAULT_LANE = "L2"

_FM_REQUIRED = ("id", "title", "type", "owner", "last_review", "next_review")
_FM_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*(?:\n|$)", re.DOTALL)

# Tight proof-only path closure: enumerated artifact names only.
# review_bundle allows a single basename segment (no / or ..) with safe text-like
# extensions only — rejects evil.bin and path-traversal segments. The packet
# segment is likewise a single safe segment (no '.', '..' or empty).
_PROOF_ARTIFACT = (
    r"(PROOF\.json|PROOF\.json\.sig|AUDITOR_REPORT\.md|"
    r"AUDIT_[A-Z0-9_]+\.(md|json)|COMMAND_LOG\.md|HANDOFF\.md|"
    r"THREAT_MODEL\.md|VALIDATION\.json|MODEL_CALL_BUDGET\.md|"
    r"C\d+_HEAD\.txt|"
    rf"review_bundle/{_SAFE_SEG}\.(txt|json|md|diff))"
)
_PACKET_PROOF_ARTIFACT = rf"({_PROOF_ARTIFACT}|implementation-notes\.md)"
_PROOF_ONLY_ALLOWED = re.compile(
    rf"^("
    rf"proof/pr_merge/embedded-audit/pr-\d+/{_PROOF_ARTIFACT}"
    rf"|proof/{_SAFE_SEG}/{_PACKET_PROOF_ARTIFACT}"
    rf")$"
)


@dataclass
class Finding:
    code: str
    severity: str  # error|warning|info
    path: str = ""
    message: str = ""


@dataclass
class Result:
    status: str  # PASS|FAIL
    max_lane: str
    paths: list[dict[str, str]] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    proof_only: bool = False
    model_audit_required: bool = False
    notes: list[str] = field(default_factory=list)

    def add(self, code: str, severity: str, message: str, path: str = "") -> None:
        self.findings.append(Finding(code=code, severity=severity, path=path, message=message))


@dataclass(frozen=True)
class _Content:
    """Raw repository content classified before any text-only validation."""

    present: bool
    text: Optional[str] = None
    opaque: bool = False
    size: int = 0
    invalid_utf8: bool = False


def classify_path(path: str) -> str:
    norm = path.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    norm = norm.lstrip("/")
    for lane, pat in _PATH_RULES:
        if pat.search(norm):
            return lane
    return _DEFAULT_LANE


def max_lane(lanes: Iterable[str]) -> str:
    """Return the highest lane in ``lanes``; fail closed on unknown tokens.

    Any token outside ``LANE_RANK`` raises ``ValueError`` rather than ranking
    as a low lane or being echoed back verbatim. Empty input returns L0 for
    the pure function; ``evaluate`` treats an empty change set as
    ``_DEFAULT_LANE`` so an empty diff never yields the lowest lane.
    """
    best = "L0"
    for lane in lanes:
        if lane not in LANE_RANK:
            raise ValueError(f"unknown risk lane token: {lane!r}")
        if LANE_RANK[lane] > LANE_RANK[best]:
            best = lane
    return best


def _run_git(args: list[str], cwd: Path) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or f"git {' '.join(args)} failed")
    return proc.stdout


def changed_paths(base: str, head: str, cwd: Path) -> list[str]:
    out = _run_git(["diff", "--name-only", f"{base}...{head}"], cwd)
    return sorted({p.strip().replace("\\", "/") for p in out.splitlines() if p.strip()})


_L1_TUTORIAL = "docs/01-tutorials/multi-project-2.md"
# Fingerprint of the reviewed tutorial with only its two ordinary prose slots
# blanked. All metadata, links, code, structure and other text remain literal.
_L1_TUTORIAL_TEMPLATE = "048f8edc999037a2befd53ba1f59ed99838ca63ab48697396a1867a2a357735e"
_L1_SENTENCE = re.compile(r"[A-Z][A-Za-z]*(?: [A-Za-z]+){2,40}\.")


def _matches_l1_tutorial_template(raw: bytes) -> bool:
    lines = raw.decode("utf-8").split("\n")
    if len(lines) != 21 or lines[-1] != "":
        return False
    if not _L1_SENTENCE.fullmatch(lines[14]):
        return False
    if not lines[17].startswith("- ") or not _L1_SENTENCE.fullmatch(lines[17][2:]):
        return False
    lines[14], lines[17] = "<prose>", "- <prose>"
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest() == _L1_TUTORIAL_TEMPLATE


@dataclass(frozen=True)
class _L1TutorialRange:
    base: str
    head: str
    text: str


def _prove_l1_tutorial_range(base: str, head: str, cwd: Path) -> Optional[_L1TutorialRange]:
    """Return the pinned head only for the literal clean committed pilot."""
    if any(k.startswith("GIT_") for k in os.environ):
        return None
    env = os.environ.copy()
    env["GIT_OPTIONAL_LOCKS"] = "0"

    def git_bytes(*args: str) -> bytes:
        return subprocess.check_output(
            ["git", "--no-replace-objects", *args], cwd=cwd,
            env=env, stderr=subprocess.PIPE, timeout=15,
        )

    def git(*args: str) -> str:
        return git_bytes(*args).decode("utf-8")

    def commit(ref: str) -> str:
        oid = git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").strip()
        if not re.fullmatch(r"[0-9a-f]{40}", oid):
            raise ValueError("unsupported commit identity")
        return oid

    def clean() -> bool:
        return not git("status", "--porcelain=v1", "--untracked-files=all", "--ignore-submodules=none")

    try:
        # Require an ancestor and the checked-out head. This prevents a range
        # alias or a staging/working-tree change from standing in for the proof.
        if head != "HEAD" and not re.fullmatch(r"[0-9a-f]{40}", head):
            return None
        if Path(git("rev-parse", "--show-toplevel").rstrip("\n")).resolve() != cwd.resolve():
            return None
        if base.startswith("-"):
            return None
        base_oid, head_oid = commit(base), commit(head)
        if commit("HEAD") != head_oid or not clean():
            return None
        if git("merge-base", "--all", base_oid, head_oid).strip() != base_oid:
            return None
        raw = git("diff", "--raw", "-z", "--abbrev=40", "--no-renames", "--no-relative",
                  "--no-ext-diff", "--no-textconv", "--ignore-submodules=none", base_oid, head_oid, "--")
        match = re.fullmatch(
            r":100644 100644 ([0-9a-f]{40}) ([0-9a-f]{40}) M\x00"
            + re.escape(_L1_TUTORIAL) + r"\x00",
            raw,
        )
        if not match or match[1] == match[2]:
            return None
        if (cwd / _L1_TUTORIAL).is_symlink():
            return None
        old_blob = git_bytes("cat-file", "blob", match[1])
        new_blob = git_bytes("cat-file", "blob", match[2])
        if not all(_matches_l1_tutorial_template(blob) for blob in (old_blob, new_blob)):
            return None
        if (cwd / _L1_TUTORIAL).read_bytes() != new_blob:
            return None
        if not (clean() and commit("HEAD") == head_oid and commit(base) == base_oid):
            return None
        return _L1TutorialRange(base_oid, head_oid, new_blob.decode("utf-8"))
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError):
        return None


def read_blob(ref: str, path: str, cwd: Path) -> Optional[str]:
    """Read a UTF-8 Git blob for legacy callers.

    Evaluation uses ``_read_content`` so an opaque blob is distinguishable from
    a missing path.  This wrapper intentionally keeps the historical return
    type for callers that only need textual signature/proof presence checks.
    """
    content = _read_content_from_blob(ref, path, cwd)
    return content.text if content.present and not content.invalid_utf8 else None


def _read_blob_bytes(ref: str, path: str, cwd: Path) -> Optional[bytes]:
    proc = subprocess.run(
        ["git", "show", f"{ref}:{path}"],
        cwd=cwd,
        capture_output=True,
        text=False,
        check=False,
    )
    if proc.returncode != 0:
        return None
    return proc.stdout


def _classify_bytes(raw: bytes, path: str) -> _Content:
    # The embedded-audit bundle is intentionally opaque; do not decode ZIP
    # bytes merely because a particular archive happens to be UTF-8-decodable.
    if path.replace("\\", "/").lower().endswith("review_bundle/audit_inputs.zip"):
        return _Content(present=True, opaque=True, size=len(raw))
    try:
        return _Content(present=True, text=raw.decode("utf-8"), size=len(raw))
    except UnicodeDecodeError:
        required_text = path.lower().endswith((".json", ".md"))
        return _Content(
            present=True,
            opaque=not required_text,
            size=len(raw),
            invalid_utf8=required_text,
        )


def _read_content_from_blob(ref: str, path: str, cwd: Path) -> _Content:
    raw = _read_blob_bytes(ref, path, cwd)
    if raw is None:
        return _Content(present=False)
    return _classify_bytes(raw, path)


def _read_content(
    path: str,
    *,
    cwd: Path,
    head: str,
    file_text: Optional[dict[str, str]],
) -> _Content:
    if file_text is not None and path in file_text:
        return _classify_bytes(file_text[path].encode("utf-8"), path)
    wt = cwd / path
    if head in {"HEAD", ""} and wt.is_file():
        return _classify_bytes(wt.read_bytes(), path)
    return _read_content_from_blob(head, path, cwd)


def parse_frontmatter(text: str) -> Optional[dict[str, Any]]:
    m = _FM_RE.match(text)
    if not m:
        return None
    data: dict[str, Any] = {}
    for line in m.group(1).splitlines():
        if not line.strip() or line.strip().startswith("#"):
            continue
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        data[key.strip()] = val.strip().strip("'\"")
    return data


def validate_frontmatter(path: str, text: str, result: Result) -> None:
    fm = parse_frontmatter(text)
    if fm is None:
        result.add(
            "frontmatter_missing",
            "error",
            "Markdown lacks YAML frontmatter block; docs-frontmatter-guard would modify it",
            path,
        )
        return
    missing = [k for k in _FM_REQUIRED if k not in fm or not str(fm.get(k, "")).strip()]
    if missing:
        result.add(
            "frontmatter_incomplete",
            "error",
            f"Missing frontmatter keys: {', '.join(missing)}; hook would modify file",
            path,
        )


def validate_task_packet_json(path: str, text: str, result: Result, cwd: Path) -> None:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        result.add("packet_json_invalid", "error", f"JSON parse error: {exc}", path)
        return
    schema_path = cwd / "docs/03-reference/spec/dopetask/dopetask-canonical-spec.json"
    if not schema_path.is_file():
        result.add("packet_schema_missing", "warning", f"Schema not found: {schema_path}", path)
        return
    try:
        import jsonschema  # type: ignore
    except ImportError:
        result.add("jsonschema_unavailable", "warning", "jsonschema not installed; skipped schema check", path)
        return
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    validator = jsonschema.Draft7Validator(schema)
    errors = sorted(validator.iter_errors(payload), key=lambda e: list(e.path))
    if errors:
        msg = "; ".join(
            f"{'/'.join(map(str, e.path)) or '(root)'}: {e.message}" for e in errors[:5]
        )
        result.add("packet_schema_fail", "error", msg, path)


def validate_proof_json(path: str, text: str, result: Result, cwd: Path) -> None:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        result.add("proof_json_invalid", "error", f"JSON parse error: {exc}", path)
        return
    if "embedded_audit" not in payload:
        # Only enforce for paths under include pattern used by CI validator
        if re.match(r"^proof/TP-DMX-.*/PROOF\.json$", path.replace("\\", "/")):
            result.add(
                "proof_missing_embedded_audit",
                "error",
                "PROOF.json missing top-level embedded_audit (required for TP-DMX-* packages)",
                path,
            )
        return
    schema_path = cwd / "schemas/proof/embedded_audit.schema.json"
    if not schema_path.is_file():
        result.add("audit_schema_missing", "warning", "embedded_audit schema missing", path)
        return
    try:
        import jsonschema  # type: ignore
    except ImportError:
        result.add("jsonschema_unavailable", "warning", "jsonschema not installed; skipped proof schema", path)
        return
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    embedded = payload["embedded_audit"]
    if not isinstance(embedded, dict):
        result.add("proof_embedded_not_object", "error", "embedded_audit must be object", path)
        return
    validator = jsonschema.Draft7Validator(schema)
    errors = sorted(validator.iter_errors(embedded), key=lambda e: list(e.path))
    if errors:
        msg = "; ".join(
            f"{'/'.join(map(str, e.path)) or '(root)'}: {e.message}" for e in errors[:5]
        )
        result.add("proof_schema_fail", "error", msg, path)


def _load_json_object(text: str) -> Optional[dict[str, Any]]:
    try:
        data = json.loads(text)
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def _is_quarantine_skipped_proof(text: str, *, cwd: Path | None = None) -> bool:
    """True when PROOF.json is a schema-valid SKIPPED quarantine (not audited PASS).

    Fail closed: missing jsonschema, missing schema file, or schema-invalid
    SKIPPED objects do not activate quarantine.
    """
    data = _load_json_object(text)
    if not data:
        return False
    embedded = data.get("embedded_audit")
    if not isinstance(embedded, dict):
        return False
    if embedded.get("status") != "SKIPPED":
        return False
    if not str(embedded.get("skip_reason") or "").strip():
        return False
    try:
        import jsonschema  # type: ignore
    except ImportError:
        return False
    schema_path = (cwd or REPO_ROOT) / "schemas/proof/embedded_audit.schema.json"
    if not schema_path.is_file():
        return False
    try:
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        jsonschema.Draft7Validator(schema).validate(embedded)
    except Exception:
        return False
    return True


def _resolve_text(
    path: str,
    *,
    cwd: Path,
    head: str,
    file_text: Optional[dict[str, str]],
) -> Optional[str]:
    content = _read_content(path, cwd=cwd, head=head, file_text=file_text)
    return content.text if content.present and not content.invalid_utf8 else None


def validate_proof_only_closure(
    paths: list[str],
    result: Result,
    *,
    content_head: Optional[str],
    proof_head: Optional[str],
    audited_head: Optional[str],
    cwd: Path,
    head: str = "HEAD",
    file_text: Optional[dict[str, str]] = None,
    quarantine_mode: bool = False,
) -> None:
    """Fail closed on escaped paths / head binding; audited PASS requires signatures.

    Quarantine mode (explicit flag or detected SKIPPED PROOF.json):
      - requires content_head + proof_head only (not audited_head)
      - forbids PROOF.json.sig (no audit-pass signature on NOT_PROVEN quarantine)
      - requires each PROOF.json to be schema-shaped SKIPPED with non-empty skip_reason
    Audited proof-only successor mode (default):
      - requires content_head + audited_head + proof_head
      - requires audited_head == content_head
      - requires PROOF.json.sig for every PROOF.json
    """
    norm_paths = [p.replace("\\", "/") for p in paths]
    escaped = [p for p in norm_paths if not _PROOF_ONLY_ALLOWED.match(p)]
    if escaped:
        for p in escaped:
            result.add(
                "proof_only_escaped_path",
                "error",
                "Path outside proof-only allowlist in proof-only successor",
                p,
            )
        return
    result.proof_only = True
    result.notes.append("All changed paths are within proof-only allowlist")

    # Detect quarantine from PROOF.json bodies (or explicit flag).
    # Prefer bound proof_head blob over working-tree HEAD so a dirty SKIPPED
    # copy cannot relax signature checks for committed PASS bytes.
    blob_ref = proof_head if proof_head and proof_head not in {"HEAD", ""} else head
    proof_json_paths = [p for p in norm_paths if p.endswith("PROOF.json")]
    quarantine_hits: list[str] = []
    non_quarantine_proofs: list[str] = []
    for path in proof_json_paths:
        content = _read_content(path, cwd=cwd, head=blob_ref, file_text=file_text)
        if content.invalid_utf8:
            result.add(
                "invalid_utf8",
                "error",
                "Required JSON/Markdown text is not valid UTF-8",
                path,
            )
            continue
        text = content.text if content.present else None
        if text is None:
            # deleted PROOF.json — neither audited-pass nor quarantine
            continue
        if _is_quarantine_skipped_proof(text, cwd=cwd):
            quarantine_hits.append(path)
        else:
            non_quarantine_proofs.append(path)

    if quarantine_mode or quarantine_hits:
        if non_quarantine_proofs:
            for path in non_quarantine_proofs:
                result.add(
                    "quarantine_mixed_proof_status",
                    "error",
                    "Quarantine mode requires every PROOF.json to be status=SKIPPED "
                    "with non-empty skip_reason (no audited PASS in the same package)",
                    path,
                )
            return
        if not quarantine_hits and quarantine_mode:
            result.add(
                "quarantine_missing_skipped_proof",
                "error",
                "Quarantine mode requires at least one PROOF.json with status=SKIPPED "
                "and non-empty skip_reason",
            )
            return
        result.notes.append(
            "Quarantine mode: SKIPPED post-merge/exact-head-NOT_PROVEN package "
            "(signature forbidden; audited_head not required)"
        )
        missing = [
            name
            for name, value in (
                ("content_head", content_head),
                ("proof_head", proof_head),
            )
            if not value
        ]
        if missing:
            result.add(
                "proof_only_missing_heads",
                "error",
                "Quarantine mode requires --content-head and --proof-head "
                f"(missing: {', '.join(missing)}; audited_head is not required)",
            )
            return
    else:
        # Fail closed: audited proof-only successors must bind all three heads.
        missing = [
            name
            for name, value in (
                ("content_head", content_head),
                ("audited_head", audited_head),
                ("proof_head", proof_head),
            )
            if not value
        ]
        if missing:
            result.add(
                "proof_only_missing_heads",
                "error",
                "Proof-only mode requires --content-head, --audited-head, and --proof-head "
                f"(missing: {', '.join(missing)})",
            )
            return

        if audited_head != content_head:
            result.add(
                "proof_only_stale_content_head",
                "error",
                f"audited_head {audited_head} != content_head {content_head}",
            )

    # proof head must be descendant of content head
    proc = subprocess.run(
        ["git", "merge-base", "--is-ancestor", content_head, proof_head],  # type: ignore[arg-type]
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        result.add(
            "proof_only_ancestry_fail",
            "error",
            f"content_head {content_head} is not an ancestor of proof_head {proof_head}",
        )

    # Fail closed: derive the real content_head..proof_head delta from git.
    # Caller-supplied --paths cannot redefine a non-proof delta as proof-only.
    delta_proc = subprocess.run(
        ["git", "diff", "--name-only", f"{content_head}..{proof_head}"],  # type: ignore[arg-type]
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if delta_proc.returncode != 0:
        result.add(
            "proof_only_delta_unreadable",
            "error",
            "Unable to read git diff for content_head..proof_head; cannot prove proof-only closure",
        )
        return
    derived = sorted(
        {
            p.strip().replace("\\", "/")
            for p in delta_proc.stdout.splitlines()
            if p.strip()
        }
    )
    if not derived:
        result.add(
            "proof_only_empty_delta",
            "error",
            "content_head..proof_head has no changed paths",
        )
        return
    if set(norm_paths) != set(derived):
        result.add(
            "proof_only_path_mismatch",
            "error",
            "Declared paths do not exactly match git diff content_head..proof_head "
            f"(declared={len(norm_paths)} derived={len(derived)})",
        )
        # Continue validating the derived set for escape/signature closure.
    # Always enforce allowlist on the derived delta, not caller paths alone.
    norm_paths = derived
    escaped_derived = [p for p in norm_paths if not _PROOF_ONLY_ALLOWED.match(p)]
    if escaped_derived:
        for p in escaped_derived:
            result.add(
                "proof_only_escaped_path",
                "error",
                "Derived proof-only delta path outside allowlist",
                p,
            )
        return

    path_set = set(norm_paths)
    quarantine_active = quarantine_mode or bool(quarantine_hits)

    if quarantine_active:
        # Forbids audit-pass signatures on deliberate NOT_PROVEN quarantines.
        # Presence is tip/blob truth at proof_head — not membership in the
        # path set (a deleted PROOF.json.sig still appears in git name-only
        # diffs and must NOT be treated as a carried signature).
        for path in norm_paths:
            if not path.endswith("PROOF.json"):
                continue
            sig_path = f"{path}.sig"
            sig_present = False
            if file_text is not None and sig_path in file_text:
                # Unit-test override: synthetic payload means "carried at tip".
                sig_present = True
            elif proof_head:
                if read_blob(proof_head, sig_path, cwd) is not None:
                    sig_present = True
            if not sig_present and proof_head in {"HEAD", ""} and (cwd / sig_path).is_file():
                sig_present = True
            if sig_present:
                result.add(
                    "quarantine_forbids_signature",
                    "error",
                    "Quarantine SKIPPED package must not carry PROOF.json.sig "
                    "(do not invent or restore an audit-pass signature)",
                    path,
                )
        return

    # Audited proof-only: signature presence for every PROOF.json.
    for path in norm_paths:
        if not path.endswith("PROOF.json"):
            continue
        sig_path = f"{path}.sig"
        if sig_path in path_set:
            continue
        # Accept signature already present at proof_head blob (rare same-path update).
        if proof_head and read_blob(proof_head, sig_path, cwd) is not None:
            continue
        # Accept signature in working tree when proof_head is HEAD.
        if proof_head in {"HEAD", ""} and (cwd / sig_path).is_file():
            continue
        result.add(
            "proof_only_missing_signature",
            "error",
            "PROOF.json in proof-only successor requires co-changed or bound PROOF.json.sig",
            path,
        )


def detect_hook_would_modify(path: str, text: str, result: Result) -> None:
    """Simulate docs-frontmatter-guard check mode (no write)."""
    if not path.endswith(".md"):
        return
    if not (
        path.startswith("docs/")
        or path.startswith("task-packets/")
        or path.startswith("UPGRADES/")
    ):
        return
    # Reuse frontmatter completeness as proxy for "hook would modify"
    fm = parse_frontmatter(text)
    if fm is None or any(k not in fm or not str(fm.get(k, "")).strip() for k in _FM_REQUIRED):
        result.add(
            "hook_would_modify",
            "error",
            "docs-frontmatter-guard would modify this file; fix before push and re-run hooks",
            path,
        )


def evaluate(
    *,
    paths: list[str],
    cwd: Path,
    head: str = "HEAD",
    proof_only_mode: bool = False,
    content_head: Optional[str] = None,
    proof_head: Optional[str] = None,
    audited_head: Optional[str] = None,
    file_text: Optional[dict[str, str]] = None,
    quarantine_mode: bool = False,
    range_base: Optional[str] = None,
    _tutorial_range: Optional[_L1TutorialRange] = None,
    allowlist: Optional[list[str]] = None,
) -> Result:
    result = Result(status="PASS", max_lane="L0")
    l1_tutorial = (
        _tutorial_range is not None and paths == [_L1_TUTORIAL]
        and head == _tutorial_range.head and range_base == _tutorial_range.base
        and not (proof_only_mode or quarantine_mode or content_head or proof_head
                 or audited_head or file_text is not None)
    )
    proof_only_accepted = False

    pure_proof = bool(
        paths and all(_PROOF_ONLY_ALLOWED.match(p.replace("\\", "/")) for p in paths)
    )
    if proof_only_mode or pure_proof:
        # Auto-detect quarantine SKIPPED when heads omitted (pre-commit range only).
        eff_quarantine = quarantine_mode
        eff_content = content_head
        eff_proof = proof_head
        if pure_proof and not content_head and not proof_head and not audited_head:
            for path in paths:
                npath = path.replace("\\", "/")
                if not npath.endswith("PROOF.json"):
                    continue
                text = _resolve_text(
                    npath, cwd=cwd, head=head, file_text=file_text
                )
                if text and _is_quarantine_skipped_proof(text, cwd=cwd):
                    eff_quarantine = True
                    break
        if eff_quarantine:
            # Bind range refs only for quarantine — never invent audited_head.
            # Prefer merge-base so a moved main does not inflate the proof-only delta.
            if not eff_content and range_base:
                mb = subprocess.run(
                    ["git", "merge-base", range_base, head],
                    cwd=cwd,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                merged = (mb.stdout or "").strip()
                eff_content = merged or range_base
            if not eff_proof:
                eff_proof = head
        validate_proof_only_closure(
            paths,
            result,
            content_head=eff_content,
            proof_head=eff_proof,
            audited_head=audited_head,
            cwd=cwd,
            head=head,
            file_text=file_text,
            quarantine_mode=eff_quarantine,
        )
        # Proof-only does not escalate lane for audit budget only when closure is clean.
        if result.proof_only and not any(
            f.severity == "error"
            and (f.code.startswith("proof_only_") or f.code.startswith("quarantine_"))
            for f in result.findings
        ):
            proof_only_accepted = True
            if eff_quarantine or any("Quarantine mode" in n for n in result.notes):
                result.notes.append(
                    "Quarantine package: model re-audit of content NOT_REQUIRED "
                    "(exact-head audit NOT_PROVEN)"
                )
            else:
                result.notes.append(
                    "Proof-only successor: model re-audit of content NOT_REQUIRED"
                )

    for path in paths:
        content = (
            _classify_bytes(_tutorial_range.text.encode("utf-8"), path)
            if l1_tutorial and _tutorial_range is not None
            else _read_content(path, cwd=cwd, head=head, file_text=file_text)
        )
        if not content.present:
            # deleted path
            continue
        if content.invalid_utf8:
            if not any(f.code == "invalid_utf8" and f.path == path for f in result.findings):
                result.add(
                    "invalid_utf8",
                    "error",
                    "Required JSON/Markdown text is not valid UTF-8",
                    path,
                )
            continue
        if content.opaque:
            result.add(
                "opaque_evidence",
                "info",
                f"Opaque non-text content preserved ({content.size} bytes); "
                "textual validation skipped",
                path,
            )
            continue
        text = content.text
        assert text is not None
        if path.endswith(".md") and (
            path.startswith("docs/") or path.startswith("task-packets/")
        ):
            validate_frontmatter(path, text, result)
            detect_hook_would_modify(path, text, result)
        if re.match(r"^task-packets/.*\.json$", path.replace("\\", "/")):
            validate_task_packet_json(path, text, result, cwd)
        if path.endswith("PROOF.json") and path.startswith("proof/"):
            validate_proof_json(path, text, result, cwd)

    if allowlist is not None:
        allow = {a.replace("\\", "/") for a in allowlist}
        # support ** style prefix: trailing /**
        def allowed(path: str) -> bool:
            for a in allow:
                if a.endswith("/**"):
                    if path.startswith(a[:-3]):
                        return True
                elif a.endswith("/*"):
                    if path.startswith(a[:-1]):
                        return True
                elif a == path:
                    return True
            return False

        for path in paths:
            if not allowed(path):
                result.add(
                    "allowlist_violation",
                    "error",
                    "Path outside provided allowlist",
                    path,
                )
    has_errors = any(f.severity == "error" for f in result.findings)
    result.status = "FAIL" if has_errors else "PASS"
    path_rows: list[dict[str, str]] = []
    lanes: list[str] = []
    for path in sorted(paths):
        lane = classify_path(path)
        if l1_tutorial and not has_errors and lane == _DEFAULT_LANE:
            lane = "L1"
            result.notes.append("L1 pilot: verified committed prose-only tutorial diff")
        lanes.append(lane)
        path_rows.append({"path": path, "lane": lane})
    result.paths = path_rows
    if lanes:
        result.max_lane = max_lane(lanes)
    else:
        # Fail closed: an empty change set is not evidence of a low-risk change.
        result.max_lane = _DEFAULT_LANE
        result.notes.append(
            "Empty change set: no paths to classify; lane fails closed to "
            f"{_DEFAULT_LANE} (model audit required)"
        )
    if proof_only_accepted:
        result.max_lane = "L0"
    result.model_audit_required = result.max_lane in {"L2", "L3"}

    return result


def to_dict(result: Result) -> dict[str, Any]:
    return {
        "status": result.status,
        "max_lane": result.max_lane,
        "model_audit_required": result.model_audit_required,
        "proof_only": result.proof_only,
        "paths": result.paths,
        "findings": [asdict(f) for f in result.findings],
        "notes": result.notes,
        "model_call_budget": {
            "L0": {"implementer": 0, "auditor": 0},
            "L1": {"implementer": 1, "auditor": 0},
            "L2": {"implementer": 1, "auditor": 1},
            "L3": {"implementer": 1, "auditor": 1, "operator_gate": True},
        }.get(result.max_lane, {}),
    }


def format_text(result: Result) -> str:
    lines = [
        f"status={result.status}",
        f"max_lane={result.max_lane}",
        f"model_audit_required={result.model_audit_required}",
        f"proof_only={result.proof_only}",
        f"paths={len(result.paths)}",
    ]
    for row in result.paths:
        lines.append(f"  [{row['lane']}] {row['path']}")
    if result.notes:
        lines.append("notes:")
        for n in result.notes:
            lines.append(f"  - {n}")
    if result.findings:
        lines.append("findings:")
        for f in result.findings:
            loc = f" ({f.path})" if f.path else ""
            lines.append(f"  - [{f.severity}] {f.code}{loc}: {f.message}")
    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base", default=None, help="Git base ref (e.g. origin/main)")
    p.add_argument("--head", default="HEAD", help="Git head ref (default HEAD)")
    p.add_argument("--paths", nargs="*", help="Explicit paths (skip git diff)")
    p.add_argument("--repo", type=Path, default=REPO_ROOT, help="Repository root")
    p.add_argument("--format", choices=("text", "json"), default="text")
    p.add_argument("--proof-only", action="store_true", help="Force proof-only closure checks")
    p.add_argument(
        "--quarantine",
        action="store_true",
        help=(
            "Post-merge / exact-head-NOT_PROVEN quarantine mode: require content_head+proof_head, "
            "require PROOF.json status=SKIPPED, and forbid PROOF.json.sig"
        ),
    )
    p.add_argument("--content-head", default=None, help="Frozen content head SHA")
    p.add_argument("--proof-head", default=None, help="Proof-only successor head SHA")
    p.add_argument("--audited-head", default=None, help="Audited content head SHA")
    p.add_argument("--allowlist", nargs="*", help="If set, fail when changed path outside allowlist")
    return p


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    cwd = args.repo.resolve()
    if not (cwd / ".git").exists() and not (cwd / "pyproject.toml").exists():
        print(f"error: not a repo root: {cwd}", file=sys.stderr)
        return 2

    # Honor pre-commit --from-ref/--to-ref range when present so the hook
    # validates the selected commit range, not an empty working tree.
    if args.base is None:
        env_base = os.environ.get("PRE_COMMIT_FROM_REF") or os.environ.get("PRE_COMMIT_ORIGIN")
        env_head = os.environ.get("PRE_COMMIT_TO_REF") or os.environ.get("PRE_COMMIT_SOURCE")
        if env_base:
            args.base = env_base
            if env_head and args.head == "HEAD":
                args.head = env_head

    try:
        if args.paths is not None:
            # Explicit --paths skips git diff. A bare `--paths` (empty list) must
            # not silently fall back to the working-tree diff: refuse it.
            if not args.paths:
                print(
                    "error: --paths given with no paths; refusing empty validation",
                    file=sys.stderr,
                )
                return 2
            paths = sorted({p.replace("\\", "/") for p in args.paths})
        elif args.base:
            paths = changed_paths(args.base, args.head, cwd)
        else:
            # Staged + unstaged vs HEAD (local commit without from-ref range)
            staged = _run_git(["diff", "--cached", "--name-only"], cwd)
            unstaged = _run_git(["diff", "--name-only"], cwd)
            paths = sorted(
                {
                    p.strip().replace("\\", "/")
                    for p in (staged + "\n" + unstaged).splitlines()
                    if p.strip()
                }
            )
            # Fail closed for always_run hook with no selected range and no paths:
            # require explicit base or paths rather than validating the empty set.
            if not paths and args.paths is None:
                print(
                    "error: no changed paths and no --base/PRE_COMMIT_FROM_REF; "
                    "refusing empty validation",
                    file=sys.stderr,
                )
                return 2
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    tutorial_range = None
    if (args.paths is None and args.base and paths == [_L1_TUTORIAL]
            and not (args.proof_only or args.quarantine or args.content_head
                     or args.proof_head or args.audited_head)):
        tutorial_range = _prove_l1_tutorial_range(args.base, args.head, cwd)

    result = evaluate(
        paths=paths,
        cwd=cwd,
        head=tutorial_range.head if tutorial_range else args.head,
        proof_only_mode=args.proof_only or args.quarantine,
        content_head=args.content_head,
        proof_head=args.proof_head,
        audited_head=args.audited_head,
        quarantine_mode=args.quarantine,
        range_base=tutorial_range.base if tutorial_range else args.base,
        _tutorial_range=tutorial_range,
        allowlist=args.allowlist,
    )

    if args.format == "json":
        sys.stdout.write(json.dumps(to_dict(result), indent=2, sort_keys=True) + "\n")
    else:
        sys.stdout.write(format_text(result))
    return 0 if result.status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

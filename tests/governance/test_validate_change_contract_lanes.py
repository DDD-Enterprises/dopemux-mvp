"""Fail-closed lane classification tests for validate_change_contract.py.

Covers three audited defects:
  F1 — L3 secret / CI-action / auth-code paths missed by the path rules.
  F2 — L0 proof rules broader than the proof-only closure allowlist and
       traversal segments accepted by the packet segment.
  F3 — max_lane() ranking unknown tokens / empty input as a low lane.

Pure functions only; no network, no git fixtures.
"""
from __future__ import annotations

import pytest

from scripts.governance.validate_change_contract import (
    _PROOF_ONLY_ALLOWED,
    classify_path,
    evaluate,
    max_lane,
)

# --- F1 -----------------------------------------------------------------------

F1_L3_PATHS = [
    ".env.production",
    ".env.local",
    "config/secrets.yaml",
    "config/credentials.json",
    ".github/actions/setup/action.yml",
    "src/x/authentication.py",
    "src/authz/policy.py",
    "src/x/auth_handler.py",
    "src/authn/__init__.py",
    "src/oauth/client.py",
]


@pytest.mark.parametrize("path", F1_L3_PATHS)
def test_f1_secret_ci_action_and_auth_paths_are_l3(path: str) -> None:
    assert classify_path(path) == "L3"


@pytest.mark.parametrize(
    "path",
    [
        "src/x/author.py",  # 'auth' prefix inside a longer word is not auth code
        "src/x/authors.md",
        "docs/environment.md",
        # token inside a longer directory name is not an auth component
        "audit_inputs/DR-FLEET-PLAN-AUTH-2026-07-13/00-control/RUN-CONTROL.md",
    ],
)
def test_f1_auth_rule_does_not_match_unrelated_words(path: str) -> None:
    assert classify_path(path) != "L3"


# --- F2 -----------------------------------------------------------------------

CRITICAL_PROOF_ONLY_DELTA = [
    "proof/TP-DMX-PR1447-L3-AUDIT-002/PROOF.json",
    "proof/TP-DMX-PR1447-L3-AUDIT-002/AUDITOR_REPORT.md",
    "proof/TP-DMX-PR1447-L3-AUDIT-002/review_bundle/AUDITOR_VERDICT.json",
    "proof/TP-DMX-PR1447-L3-AUDIT-002/review_bundle/AUDIT_INPUT.md",
    "proof/TP-DMX-PR1447-L3-AUDIT-002/review_bundle/AUDIT_INVOCATION.txt",
    "proof/TP-DMX-PR1447-L3-AUDIT-002/review_bundle/AUDIT_OUTPUT_RAW.json",
    "proof/TP-DMX-PR1447-L3-AUDIT-002/review_bundle/CI_EVIDENCE.json",
    "proof/TP-DMX-PR1447-L3-AUDIT-002/review_bundle/DIFF_NAME_STATUS.txt",
    "proof/TP-DMX-PR1447-L3-AUDIT-002/review_bundle/HEAD.txt",
    "proof/TP-DMX-PR1447-L3-AUDIT-002/review_bundle/INSTRUCTION_LIKE.json",
    "proof/pr_merge/embedded-audit/pr-1447/PROOF.json",
    "proof/pr_merge/embedded-audit/pr-1447/PROOF.json.sig",
]


@pytest.mark.parametrize(
    "path",
    [
        "proof/pr_merge/embedded-audit/pr-12/post_checkout.sh",
        "proof/pr_merge/embedded-audit/pr-12/hook.py",
        "proof/pr_merge/embedded-audit/pr-12/review_bundle/evil.bin",
        "proof/../AGENTS.md",
        "proof/./PROOF.json",
        "proof/pkg/../../AGENTS.md",
        "proof//PROOF.json",
        "proof/pkg/generators/gen_proof.py",
        "task-packets/../AGENTS.md",
    ],
)
def test_f2_non_artifact_or_traversal_proof_paths_are_not_l0(path: str) -> None:
    assert classify_path(path) != "L0"


@pytest.mark.parametrize(
    "path",
    [
        "proof/../PROOF.json",
        "proof/./PROOF.json",
        "proof/../pkg/PROOF.json",
        "proof/pr_merge/embedded-audit/pr-12/../PROOF.json",
    ],
)
def test_f2_proof_only_allowlist_rejects_traversal(path: str) -> None:
    assert _PROOF_ONLY_ALLOWED.match(path) is None


@pytest.mark.parametrize("path", CRITICAL_PROOF_ONLY_DELTA)
def test_f2_critical_pr1447_delta_stays_l0(path: str) -> None:
    assert classify_path(path) == "L0"
    assert _PROOF_ONLY_ALLOWED.match(path) is not None


def test_f2_critical_pr1447_delta_max_lane_is_l0() -> None:
    assert max_lane(classify_path(p) for p in CRITICAL_PROOF_ONLY_DELTA) == "L0"


# --- F3 -----------------------------------------------------------------------


def test_f3_unknown_token_fails_closed() -> None:
    with pytest.raises(ValueError):
        max_lane(["RED"])


def test_f3_unknown_token_cannot_rank_below_known_lanes() -> None:
    # Either raises (preferred) or escalates; it must never resolve to L1.
    try:
        lane = max_lane(["bogus", "L1"])
    except ValueError:
        return
    assert lane != "L1"
    assert lane in {"L2", "L3"}


def test_f3_normal_cases_unchanged() -> None:
    assert max_lane(["L0", "L2"]) == "L2"
    assert max_lane(["L1", "L3", "L2"]) == "L3"
    assert max_lane(["L0"]) == "L0"


def test_f3_empty_change_set_does_not_evaluate_to_l0(tmp_path) -> None:
    # `max_lane([]) == "L0"` is pinned by tests/governance/test_validate_change_contract.py
    # (test_max_lane) and is out of this packet's edit scope, so the fail-closed
    # treatment of an empty change set lives in the caller: evaluate().
    result = evaluate(paths=[], cwd=tmp_path, file_text={})
    assert result.max_lane != "L0"
    assert result.model_audit_required is True


_TUTORIAL = "docs/01-tutorials/multi-project-2.md"
_TUTORIAL_TEXT = """---
id: MULTI_PROJECT
title: Multi-Project Workflows
type: tutorial
owner: '@hu3mann'
last_review: '2026-02-01'
next_review: '2026-05-02'
author: '@hu3mann'
date: '2026-02-12'
prelude: Multi-Project Workflows (tutorial) for dopemux documentation and developer
  workflows.
---
# Multi-Project Workflows

Use Dopemux workspaces and git worktrees to keep projects isolated.

- Generate per-workspace configs with `scripts/render_workspace_configs.py`.
- Switch worktrees instead of mixing project state in one workspace.

See the [Worktree Switching Guide](../04-explanation/concepts/WORKTREE_SWITCHING_GUIDE.md).
"""
_UPDATED_PROSE = _TUTORIAL_TEXT.replace(
    "Use Dopemux workspaces and git worktrees to keep projects isolated.",
    "Use separate worktrees to keep each project isolated.",
)


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ("prose", "L1"), ("bullet", "L1"), ("commit_id", "L1"),
        ("frontmatter", "L2"), ("malformed", "L2"), ("unchanged_malformed", "L2"),
        ("link", "L2"), ("code", "L2"), ("fence", "L2"), ("structure", "L2"),
        ("inline_markup", "L2"), ("crlf", "L2"), ("invalid_utf8", "L2"),
        ("mixed", "L3"), ("wrong_path", "L2"),
        ("add", "L2"), ("delete", "L2"), ("rename", "L2"), ("mode", "L2"),
        ("symlink", "L2"), ("dirty", "L2"), ("staged", "L2"),
        ("dirty_match_head", "L2"), ("aliases", "L2"), ("checkout_mismatch", "L2"),
        ("paths_only", "L2"), ("paths_and_base", "L2"), ("no_range", "L2"),
        ("no_delta", "L2"), ("nonancestor", "L2"),
        ("explicit_head", "L1"), ("allowlist_match", "L1"), ("allowlist_denied", "L2"),
        ("untracked", "L2"), ("git_override", "L2"), ("subdir", "L2"),
        ("proof_only", "L2"), ("quarantine", "L2"), ("content_head", "L2"),
        ("proof_head", "L2"), ("audited_head", "L2"),
        ("base_template_mismatch", "L2"),
    ],
)
def test_literal_tutorial_l1_cli(tmp_path, case, expected) -> None:
    import json
    from pathlib import Path
    import subprocess
    import sys

    def git(*args):
        return subprocess.check_output(["git", "-C", str(tmp_path), *args], text=True).strip()

    def save(label):
        git("add", "-A")
        git("commit", "-qm", label)

    git("init", "-q")
    git("config", "user.name", "Pilot Fixture")
    git("config", "user.email", "pilot@example.invalid")
    git("config", "core.fileMode", "true")
    git("config", "core.autocrlf", "false")
    git("config", "commit.gpgsign", "false")
    git("config", "core.hooksPath", str(tmp_path / ".git" / "not-a-hook-dir"))
    (tmp_path / "README.md").write_text("start\n")
    tutorial = tmp_path / _TUTORIAL
    tutorial.parent.mkdir(parents=True)
    wrong = tutorial.with_name("different-tutorial.md")
    target = wrong if case == "wrong_path" else tutorial
    malformed = _TUTORIAL_TEXT.replace("owner: '@hu3mann'", "owner")
    if case != "add":
        before = malformed if case == "unchanged_malformed" else _TUTORIAL_TEXT
        if case == "base_template_mismatch":
            before = before.replace("type: tutorial", "type: reference")
        target.write_text(before)
    save("base")
    base = git("rev-parse", "HEAD")

    edited = {
        "bullet": _TUTORIAL_TEXT.replace("Switch worktrees instead of mixing project state in one workspace.",
                                         "Switch worktrees to keep project state separate."),
        "frontmatter": _UPDATED_PROSE.replace("type: tutorial", "type: reference"),
        "malformed": malformed,
        "unchanged_malformed": malformed.replace("Use Dopemux", "Use other"),
        "link": _UPDATED_PROSE.replace("WORKTREE_SWITCHING_GUIDE.md", "OTHER.md"),
        "code": _UPDATED_PROSE.replace("render_workspace_configs.py", "other.py"),
        "fence": _UPDATED_PROSE.replace("Use separate", "```\nUse separate"),
        "structure": _UPDATED_PROSE.replace("# Multi-Project", "## Multi-Project"),
        "inline_markup": _UPDATED_PROSE.replace("separate", "**separate**"),
        "crlf": _UPDATED_PROSE.replace("\n", "\r\n"),
    }.get(case, _UPDATED_PROSE)
    if case == "delete":
        tutorial.unlink()
    elif case == "rename":
        tutorial.rename(wrong)
    elif case == "symlink":
        tutorial.unlink()
        tutorial.symlink_to("different-tutorial.md")
    elif case == "invalid_utf8":
        tutorial.write_bytes(b"\xff")
    elif case != "no_delta":
        target.write_bytes(edited.encode())
    if case == "mixed":
        (tmp_path / ".env.local").write_text("test=fixture\n")
    if case == "mode":
        tutorial.chmod(0o755)
    if case not in {"no_range", "no_delta"}:
        save("change")
    head = git("rev-parse", "HEAD")
    if case == "dirty":
        tutorial.write_text(_TUTORIAL_TEXT)
    if case == "staged":
        tutorial.write_text(_TUTORIAL_TEXT)
        git("add", "-A")
    if case == "dirty_match_head":
        tutorial.write_text(_TUTORIAL_TEXT)
        git("add", "-A")
        tutorial.write_text(_UPDATED_PROSE)
    if case == "untracked":
        (tmp_path / "scratch.txt").write_text("not staged\n")
    if case == "aliases":
        git("branch", "head-alias")
    if case == "checkout_mismatch":
        git("checkout", "--detach", base)
    if case == "nonancestor":
        git("checkout", "--detach", base)
        (tmp_path / "README.md").write_text("new base\n")
        save("diverge")
        base = git("rev-parse", "HEAD")
        git("checkout", "--detach", head)

    tool = Path(__file__).resolve().parents[2] / "scripts/governance/validate_change_contract.py"
    from os import environ
    env = {k: v for k, v in environ.items() if not k.startswith(("GIT_", "PRE_COMMIT_"))}
    if case == "git_override":
        env["GIT_DIR"] = str(tmp_path / ".git")
    repo = tmp_path
    if case == "subdir":
        repo = tutorial.parent
        (repo / "pyproject.toml").touch()

    args = [sys.executable, str(tool), "--repo", str(repo), "--format", "json"]
    if case != "paths_only" and case != "no_range":
        args += ["--base", base]
    if case in {"paths_only", "paths_and_base"}:
        args += ["--paths", _TUTORIAL]
    if case in {"commit_id", "checkout_mismatch"}:
        args += ["--head", head]
    if case == "aliases":
        args += ["--head", "head-alias"]
    if case == "explicit_head":
        args += ["--head", "HEAD"]
    if case in {"allowlist_match", "allowlist_denied"}:
        args += ["--allowlist", _TUTORIAL if case == "allowlist_match" else "docs/other.md"]
    if case in {"proof_only", "quarantine"}:
        args += ["--" + case.replace("_", "-")]
    if case in {"content_head", "proof_head", "audited_head"}:
        args += ["--" + case.replace("_", "-"), head]
    run = subprocess.run(args, text=True, capture_output=True, check=False, env=env)
    assert run.returncode in (0, 1), (run.stdout, run.stderr)
    result = json.loads(run.stdout)
    assert result["max_lane"] == expected
    assert result["model_audit_required"] == (expected != "L1")
    if case == "allowlist_denied":
        assert run.returncode == 1
        assert any(f["code"] == "allowlist_violation" for f in result["findings"])
    if expected == "L1":
        assert result["paths"] == [{"path": _TUTORIAL, "lane": "L1"}]
        assert run.returncode == 0



@pytest.mark.parametrize("sentence", [
    "", "Use.", "Use two.", "Use " + "word " * 41 + "now.", "use plain words.",
    "Use two words. ", "Use  plain words.", "Use 2 words.", "Use naïve words.",
    "Use ordinary words!", "Use plain words\nagain.",
])
def test_l1_prose_template_rejects_ambiguous_slot(sentence) -> None:
    from scripts.governance.validate_change_contract import _matches_l1_tutorial_template

    text = _TUTORIAL_TEXT.replace("Use Dopemux workspaces and git worktrees to keep projects isolated.", sentence)
    assert not _matches_l1_tutorial_template(text.encode())


def test_l1_proof_read_timeout_fails_closed(tmp_path, monkeypatch) -> None:
    import os
    import subprocess
    from scripts.governance.validate_change_contract import _prove_l1_tutorial_range

    for key in os.environ:
        if key.startswith("GIT_"):
            monkeypatch.delenv(key)

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])

    monkeypatch.setattr(subprocess, "check_output", timeout)
    assert _prove_l1_tutorial_range("main", "HEAD", tmp_path) is None

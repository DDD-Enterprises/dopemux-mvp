#!/usr/bin/env python3
"""Assemble the proof bundle for the PR #1552 contained Claude CLI (Sonnet) audit.

Usage: python3 -I assemble_pr1552_proof.py <run_dir> <worktree> <tools_dir> <validation_dir> <round1_run_dir>

Reads the checked run (CHECK.json must show every hard gate PASS) and writes, in the worktree:
- proof/TP-DMX-PR1552-L2-AUDIT-001/{PROOF.json, AUDITOR_REPORT.md, review_bundle/}  (canonical packet bundle)
- proof/pr_merge/embedded-audit/pr-1552/PROOF.json  (the PR-scoped proof the signing script signs)
The two files share identical audit_identity and embedded_audit objects (local_audit_acceptance.py
requires an exact match). The auditor's text is copied verbatim. The full raw stream stays off-repo
(CUSTODY.md lists its sha256); the bundle gets a filtered copy. Every written file is scanned for home
paths and email addresses, and the script fails closed on a hit. Nothing is committed, signed or pushed.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

PACKET = "TP-DMX-PR1552-L2-AUDIT-001"
REPO = "DDD-Enterprises/dopemux-mvp"
PR = 1552
BRANCH = "docs/claude-md-refresh"
INIT_KEEP = ("type", "subtype", "session_id", "model", "permissionMode", "tools", "mcp_servers", "apiKeySource",
             "claude_code_version", "output_style", "sandbox_enabled", "served_by_anthropic")
HOME_RE = re.compile(r"/U[s]ers/[^/\s]+/")  # bracketed so this source line cannot match itself
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")


def sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def sections(text: str) -> dict[str, str]:
    out, name, buf = {}, None, []
    for line in text.splitlines():
        if line.startswith("## "):
            if name:
                out[name] = "\n".join(buf).strip()
            name, buf = line[3:].strip(), []
        elif name:
            buf.append(line)
    if name:
        out[name] = "\n".join(buf).strip()
    return out


def finding_blocks(findings_text: str) -> dict[str, str]:
    blocks, cur, buf = {}, None, []
    for line in findings_text.splitlines():
        m = re.match(r"^### (F\d+) \|", line)
        if m:
            if cur:
                blocks[cur] = "\n".join(buf).strip()
            cur, buf = m.group(1), []
        elif cur:
            buf.append(line)
    if cur:
        blocks[cur] = "\n".join(buf).strip()
    return blocks


def bullets(text: str) -> list[str]:
    items = [re.sub(r"^[-*]\s+", "", x).strip() for x in text.splitlines() if re.match(r"^[-*]\s+", x)]
    return [i for i in items if i and i.lower() != "none."]


def scrub(obj: Any, home: str) -> Any:
    if isinstance(obj, dict):
        return {k: scrub(v, home) for k, v in obj.items()}
    if isinstance(obj, list):
        return [scrub(v, home) for v in obj]
    if isinstance(obj, str):
        return obj.replace(home, "~")
    return obj


def filter_stream(events: list) -> list:
    out = []
    for e in events:
        if e.get("type") == "rate_limit_event":
            continue
        if e.get("type") == "system" and e.get("subtype") == "init":
            init = e
            e = {k: init.get(k) for k in INIT_KEEP}
            e["n_slash_commands"] = len(init.get("slash_commands") or [])
            e["n_skills"] = len(init.get("skills") or [])
            e["n_plugins_loaded_not_listed"] = len(init.get("plugins") or [])
        out.append(json.dumps(e, sort_keys=True))
    return out


def main() -> int:
    run, wt, tools, val, r1 = (Path(a).resolve() for a in sys.argv[1:6])
    home = str(Path.home())
    check = json.loads((run / "CHECK.json").read_text(encoding="utf-8"))
    if not check.get("hard_gates_pass"):
        raise SystemExit(f"hard gates failed: {check['gates']}")
    if check.get("verdict") not in ("PASS", "PASS_WITH_RISKS"):
        print(f"note: verdict {check.get('verdict')} is not passing; the bundle records it but cannot be signed")
    man = json.loads((run / "SUBJECT-MANIFEST.json").read_text(encoding="utf-8"))
    head = subprocess.run(["git", "-C", str(wt), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
    if head != man["head_sha"]:
        raise SystemExit(f"worktree head {head} != audited head {man['head_sha']}")
    report = (run / "AUDITOR_REPORT.md").read_text(encoding="utf-8")
    secs = sections(report)
    blocks = finding_blocks(secs.get("Findings", ""))
    events = [json.loads(x) for x in (run / "raw.ndjson").read_text(encoding="utf-8").splitlines() if x.strip()]
    init = next(e for e in events if e.get("type") == "system" and e.get("subtype") == "init")
    result = next(e for e in events if e.get("type") == "result")
    usage = result.get("usage") or {}
    audited_files = [line.split("\t")[-1] for line in (run / "CHANGED_FILES.txt").read_text().splitlines() if line.strip()]

    dest = wt / "proof" / PACKET
    prdir = wt / "proof" / "pr_merge" / "embedded-audit" / f"pr-{PR}"
    for d in (dest, prdir):
        if d.exists():
            raise SystemExit(f"refusing to overwrite {d}")
    rb = dest / "review_bundle"
    rb.mkdir(parents=True)
    prdir.mkdir(parents=True)

    findings = []
    for f in check["findings"]:
        findings.append({"id": f["id"], "severity": f["severity"], "title": f["title"], "status": "OPEN",
                         "body": blocks.get(f["id"], "") +
                         f"\n[supervisor: evidence quotes {f['evidence_state']} against the prompt by AUDIT_CHECKER.py]"})
    risks = bullets(secs.get("Remaining risks", ""))
    unverifiable = bullets(secs.get("Claims not verifiable from the material", ""))
    if unverifiable:
        risks.append("Claims the auditor could not verify from the material: " + " | ".join(unverifiable))
    risks += [
        "supervisor: the tracked instruction files are named lowercase claude.md; on case-sensitive file systems (Linux, cloud sessions) Claude Code may not load them (untested). The owner chose to fix this in a separate PR after #1552 (rename, init template, configurator.py, test resource, live references, Linux CI name check).",
        "supervisor: auditor and implementer are both Anthropic models in Claude Code (Sonnet in a separate zero-tool print session; Opus in the implementer session). docs/ops/embedded-audit.md allows this route at L2; it is not cross-family.",
        "supervisor: closed-book audit; repository facts reached the auditor only through the extracts listed in review_bundle/CONTEXT_FILES.txt, collected by AUDIT_PROMPT_BUILDER.py at the audited head.",
    ]
    scan = json.loads((run / "trusted-builder" / "INSTRUCTION_LIKE.json").read_text(encoding="utf-8"))
    r1check = json.loads((r1 / "CHECK.json").read_text(encoding="utf-8"))
    r1man = json.loads((r1 / "SUBJECT-MANIFEST.json").read_text(encoding="utf-8"))
    later = subprocess.run(["git", "-C", str(wt), "rev-list", "--reverse", f"{r1man['head_sha']}..{head}"], check=True,
                           capture_output=True, text=True).stdout.split()
    if len(later) != 2:
        raise SystemExit(f"expected two fix commits after round 1, found {later}")
    fixes = [f"round 1 audit of {r1man['head_sha'][:9]} ({r1check['verdict']}): {f['id']} {f['severity']} {f['title']} - fixed in {later[0][:9]}"
             for f in r1check["findings"]]
    fixes.append(f"{later[1][:9]} narrowed the round-1 F3 fix (the workspace_id rule covers the listed ConPort tools; "
                 "workspace_summary takes user_id) and dropped an unverified clause from the F6 caveat")
    started = (run / "started_at").read_text().strip()
    finished = (run / "finished_at").read_text().strip()
    exit_code = int((run / "exit_code").read_text().strip())
    inv_cmd = (run / "invocation.txt").read_text(encoding="utf-8").splitlines()[0].strip()
    models = sorted((result.get("modelUsage") or {}).keys())
    invocation = (f"{inv_cmd} (contained: init tools [] and mcp_servers [], 0 slash commands, 0 skills, no hook events, "
                  f"no tool use, modelUsage {models}); claude {init.get('claude_code_version')}; "
                  f"session_id={init.get('session_id')}; exit={exit_code}; {started}..{finished}; one run at this head, the second audit of this PR "
                  f"(round 1 at {r1man['head_sha'][:9]} returned {r1check['verdict']}; see review_bundle/ROUND1_*); "
                  f"prompt sha256 {man['prompt_sha256']}; see review_bundle/AUDIT_INVOCATION.txt")
    commit_msg = subprocess.run(["git", "-C", str(wt), "log", "-1", "--format=%B", head], check=True,
                                capture_output=True, text=True).stdout
    trailer = "Co-Authored-By trailer present" if "Co-Authored-By: Claude Opus 5.5" in commit_msg else "no Co-Authored-By trailer"
    identity = {
        "implementer": {"runner": "claude-code", "model": f"claude-opus-5-5 (Claude Code implementer session; {trailer}; self-reported, not provider-attested)",
                        "model_family": "anthropic-claude", "runtime_family": "anthropic-claude-code"},
        "auditor": {"runner": "claude-code-cli", "model": "sonnet", "effort": "high",
                    "model_family": "anthropic-claude", "runtime_family": "anthropic-claude-code"},
        "independence": "PROVEN",
    }
    embedded = {
        "required": True, "status": check["verdict"], "auditor_tool": "claude-code-cli", "auditor_model": "sonnet",
        "invocation": invocation, "exit_code": exit_code, "report_path": f"proof/{PACKET}/AUDITOR_REPORT.md",
        "findings": findings, "fixes_applied": fixes, "remaining_risks": risks, "skip_reason": None,
        "instruction_like_content": scan,
    }
    generated_at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    vline = secs.get("Validation", "").strip().splitlines()
    cc = json.loads((val / "validate_change_contract.json").read_text(encoding="utf-8"))
    canonical = {
        "packet_id": PACKET, "tp_id": PACKET, "kind": "docs", "repo": REPO, "pr_number": PR, "risk_lane": "L2",
        "branch": BRANCH, "base": "main", "base_sha": man["base_sha"], "head_sha": head, "audited_head_sha": head,
        "audited_files": audited_files, "generated_at": generated_at,
        "implementer": "Claude Code only: claude-opus-5-5 (Claude Code session 49c36d8a), one commit " + head[:9] + ".",
        "pr_url_or_blocker": f"https://github.com/{REPO}/pull/{PR}; signing, push of this bundle and merge are operator gates",
        "audit_identity": identity, "embedded_audit": embedded,
        "prior_audits": [{"head_sha": r1man["head_sha"], "verdict": r1check["verdict"], "counts": r1check.get("counts"),
                          "prompt_sha256": r1man["prompt_sha256"], "raw_stream_sha256": sha_file(r1 / "raw.ndjson"),
                          "report": f"proof/{PACKET}/review_bundle/ROUND1_AUDITOR_REPORT.md",
                          "resolution": f"all findings fixed in {later[0][:9]} and {later[1][:9]}; re-audited at {head[:9]}"}],
        "budget_exception": {"rule": "AGENTS.md section 5 evidence economy: L2 = 1 implementer + one final independent auditor",
                             "auditor_calls": 2, "reason": f"round 1 returned {r1check['verdict']} at {r1man['head_sha'][:9]}",
                             "approved_by": "operator", "approval_text": "Fix all 9, re-audit once",
                             "approved_at": "2026-12-19 (session transcript)"},
        "auditor_run": {
            "claude_code_version": init.get("claude_code_version"), "session_id": init.get("session_id"),
            "launched": started, "stream_end": finished, "attempts": 1, "verdict": check["verdict"],
            "validation_status": vline[0] if vline else "missing", "reported_cost_usd": result.get("total_cost_usd"),
            "input_tokens": (usage.get("input_tokens") or 0) + (usage.get("cache_creation_input_tokens") or 0)
            + (usage.get("cache_read_input_tokens") or 0),
            "output_tokens": usage.get("output_tokens"), "init_model": init.get("model"), "model_usage": models,
            "prompt_sha256": man["prompt_sha256"], "subject_manifest_sha256": man["manifest_sha256"],
            "raw_stream_sha256": sha_file(run / "raw.ndjson"),
            "sentinel_echoed_first_line": check.get("info", {}).get("sentinel_first_line"),
            "gates": check["gates"],
        },
        "corroborating_audits": {
            "codex": {"role": "advisory only", "result": f"GitHub review bot completed on {head[:9]}: no findings"},
            "copilot": {"role": "advisory only", "result": "NOT_RUN (no Copilot review on this PR; none on #1547, #1542 or #1533 either)"},
            "agy": {"result": "NOT_RUN: AGY 1.6.1 could not be contained on this host (2026-12-19 canaries; tools ran always-proceed)"},
        },
        "fallback_auditor_approval": {
            "approved_by": "operator", "route_approval_text": "2", "route_approved_at": "2026-12-19 (session transcript)",
            "route_question": "AGY cannot be contained; which audit route for the Phase 0 package and PR #1552? (2 = contained Claude Code CLI with Sonnet)",
            "approval_source": "user messages in Claude Code session 49c36d8a (local session transcript, kept off-repo)",
            "exact_model": "claude-sonnet-5-5", "recorded_auditor_model": "sonnet",
            "why_not_agy": "agy 1.6.1 bare --print, --settings overrides and a locked saved-settings file all still ran write, shell and web tools always-proceed (canaries P1-P4); the owner's settings were restored byte for byte; no content was sent",
            "bounded_input": "sealed prompt only (trusted task, checks and output contract, whole PR diff, full new versions of the nine files, read-only extracts at the head, host facts, trusted scanner result, nonce sentinel); no checkout, no repository access, no tools, no MCP servers",
            "no_secret_constraints": "prompt built from git objects of the repository plus a host-facts list in ~ form; secret-pattern and email scan of added lines: 0 hits; trusted instruction-like scanner: 0 matches; every review_bundle file scanned for home paths and email addresses by PROOF_ASSEMBLER.py",
        },
        "operator_decisions": [
            "2026-12-19: the owner asked for the CLAUDE.md updates and a PR ('yes apply updates and pr').",
            "2026-12-19: after AGY failed containment, the owner chose the contained Claude Code CLI with Sonnet for both audits ('2').",
            "2026-12-19: the owner chose to mark #1552 ready for review before the audit so bot reviews land first, and to put the claude.md to CLAUDE.md rename in a separate PR after #1552.",
            "2026-12-19: after the round-1 FAIL, the owner chose 'Fix all 9, re-audit once': a second auditor call, recorded as a budget exception.",
            "Signature, push of this bundle and merge: operator.",
        ],
        "validations": [
            {"name": "git diff --check", "command": f"git diff --check {man['base_sha'][:9]} {head[:9]}",
             "result": (val / "git-diff-check.txt").read_text().strip()},
            {"name": "change contract", "command": "scripts/governance/validate_change_contract.py --base <base> --head <head> --format json --allowlist <the nine files>",
             "result": f"{cc.get('status')}; max_lane {cc.get('max_lane')}; model_audit_required {cc.get('model_audit_required')}; model_call_budget {cc.get('model_call_budget')}; findings {len(cc.get('findings') or [])}"},
            {"name": "secret and email patterns on added lines", "command": "grep over '+' lines of the diff (tokens, keys, private keys, emails)",
             "result": f"{len((val / 'secret-scan.txt').read_text().splitlines())} hits"},
            {"name": "trusted instruction-like scanner", "command": "python -m scripts.audit.pal_clink_runner --build-prompt",
             "result": f"detected={scan.get('detected')}, match_count={scan.get('match_count')}"},
        ],
        "evidence": {
            "report": f"proof/{PACKET}/AUDITOR_REPORT.md",
            "prompt": f"proof/{PACKET}/review_bundle/AUDIT_PROMPT.txt",
            "stream": f"proof/{PACKET}/review_bundle/CLAUDE_STREAM_FILTERED.ndjson",
            "checks": f"proof/{PACKET}/review_bundle/CHECK.json",
            "custody": f"proof/{PACKET}/review_bundle/CUSTODY.md",
        },
    }
    pr_scoped = {"packet_id": PACKET, "repo": REPO, "pr_number": PR, "head_sha": head, "generated_at": generated_at,
                 "audit_identity": identity, "embedded_audit": embedded}
    (dest / "PROOF.json").write_text(json.dumps(canonical, indent=2) + "\n", encoding="utf-8")
    (prdir / "PROOF.json").write_text(json.dumps(pr_scoped, indent=2) + "\n", encoding="utf-8")
    (dest / "AUDITOR_REPORT.md").write_text(report if report.endswith("\n") else report + "\n", encoding="utf-8")

    copies = {"prompt.txt": "AUDIT_PROMPT.txt", "SUBJECT-MANIFEST.json": "SUBJECT-MANIFEST.json", "PR.diff": "PR.diff",
              "CHANGED_FILES.txt": "CHANGED_FILES.txt", "CONTEXT_FILES.txt": "CONTEXT_FILES.txt",
              "trusted-builder/INSTRUCTION_LIKE.json": "INSTRUCTION_LIKE.json",
              "trusted-builder/TRUSTED_BUILDER_PROMPT.txt": "TRUSTED_BUILDER_PROMPT.txt"}
    for src, name in copies.items():
        shutil.copyfile(run / src, rb / name)
    for src, name in (("build_pr1552_prompt.py", "AUDIT_PROMPT_BUILDER.py"), ("assemble_pr1552_proof.py", "PROOF_ASSEMBLER.py")):
        shutil.copyfile(run.parent / src, rb / name)
    shutil.copyfile(tools / "run_shard.sh", rb / "AUDIT_RUNNER.sh")
    shutil.copyfile(tools / "check_shard.py", rb / "AUDIT_CHECKER.py")
    for name in ("git-diff-check.txt", "validate_change_contract.json", "secret-scan.txt"):
        shutil.copyfile(val / name, rb / f"VALIDATION_{name}")
    chk = scrub(check, home)
    (chk.get("info", {}).get("init") or {}).pop("cwd", None)
    chk["shard_dir"] = "(off-repo run directory, see CUSTODY.md)"
    (rb / "CHECK.json").write_text(json.dumps(chk, indent=2) + "\n", encoding="utf-8")
    (rb / "CLAUDE_STREAM_FILTERED.ndjson").write_text("\n".join(filter_stream(events)) + "\n", encoding="utf-8")
    shutil.copyfile(r1 / "AUDITOR_REPORT.md", rb / "ROUND1_AUDITOR_REPORT.md")
    shutil.copyfile(r1 / "prompt.txt", rb / "ROUND1_AUDIT_PROMPT.txt")
    shutil.copyfile(r1 / "SUBJECT-MANIFEST.json", rb / "ROUND1_SUBJECT-MANIFEST.json")
    shutil.copyfile(run.parent / "build_pr1552_prompt.round1.py", rb / "ROUND1_AUDIT_PROMPT_BUILDER.py")
    r1chk = scrub(r1check, home)
    (r1chk.get("info", {}).get("init") or {}).pop("cwd", None)
    r1chk["shard_dir"] = "(off-repo run directory, see CUSTODY.md)"
    (rb / "ROUND1_CHECK.json").write_text(json.dumps(r1chk, indent=2) + "\n", encoding="utf-8")
    r1events = [json.loads(x) for x in (r1 / "raw.ndjson").read_text(encoding="utf-8").splitlines() if x.strip()]
    (rb / "ROUND1_CLAUDE_STREAM_FILTERED.ndjson").write_text("\n".join(filter_stream(r1events)) + "\n", encoding="utf-8")
    (rb / "AUDIT_INVOCATION.txt").write_text(
        f"command (run from an empty scratch folder, prompt on stdin):\n{inv_cmd}\n"
        f"claude_code_version: {init.get('claude_code_version')}\nsession_id: {init.get('session_id')}\n"
        f"started_at: {started}\nfinished_at: {finished}\nexit_code: {exit_code}\n"
        f"cost_usd: {result.get('total_cost_usd')}\nduration_ms: {result.get('duration_ms')}\nmodel_usage: {models}\n"
        f"gates: {json.dumps(check['gates'], sort_keys=True)}\n"
        "route qualification: canaries C4 (2026-12-19, logged in) and C5 (final flags, outputStyle default) passed; "
        "the same gates are re-checked on this run's own init and result events (CHECK.json).\n", encoding="utf-8")
    (rb / "CUSTODY.md").write_text(
        "# Off-repo custody\n\nOriginals kept outside the repository (the diff and the context are rebuildable with "
        f"`git diff {man['base_sha']}..{head}` and `git show {head}:<path>`):\n\n"
        + "".join(f"- `{str(d / n).replace(home, '~')}` sha256 `{sha_file(d / n)}`\n"
                  for d in (run, r1) for n in ("raw.ndjson", "prompt.txt", "AUDITOR_REPORT.md", "stderr.txt"))
        + "\nThe raw stream is withheld because its init event lists local paths, plugins, memory paths and rate-limit "
          "data; `CLAUDE_STREAM_FILTERED.ndjson` keeps the containment fields, the reply and the result event.\n",
        encoding="utf-8")
    (rb / "INDEPENDENCE.md").write_text(
        "# Independence basis (L2)\n\n"
        f"- The implementer (Claude Opus 5.5 in a Claude Code session) wrote commit {head[:9]}. The auditor is a "
        f"separate OS process and session (`claude -p`, `--no-session-persistence`, session_id {init.get('session_id')}), "
        "model claude-sonnet-5-5.\n"
        "- The auditor had zero tools and no MCP servers (init event), so it saw only the prompt built by "
        "`AUDIT_PROMPT_BUILDER.py`; it shares no context with the implementer session.\n"
        "- docs/ops/embedded-audit.md (Local Claude Code / CLI route) accepts this when the auditing session is not the "
        "one that wrote the diff. Model-family separation is enforced only at L3 "
        "(scripts/audit/local_audit_acceptance.py); this PR is L2.\n", encoding="utf-8")

    hits = []
    for p in sorted([*dest.rglob("*"), prdir / "PROOF.json"]):
        if p.is_file():
            text = p.read_text(encoding="utf-8", errors="replace")
            if home in text or HOME_RE.search(text):
                hits.append(f"{p.relative_to(wt)}: home path")
            for m in EMAIL.finditer(text):
                if not m.group(0).endswith("@anthropic.com"):
                    hits.append(f"{p.relative_to(wt)}: email-like {m.group(0)!r}")
    if hits:
        print(json.dumps({"privacy_scan": "FAIL", "hits": hits[:20]}, indent=2))
        return 1
    print(json.dumps({"proof_dir": str(dest.relative_to(wt)), "pr_proof": str((prdir / 'PROOF.json').relative_to(wt)),
                      "status": check["verdict"], "findings": len(findings), "risks": len(risks), "privacy_scan": "PASS"}))
    return 0


if __name__ == "__main__":
    sys.exit(main())

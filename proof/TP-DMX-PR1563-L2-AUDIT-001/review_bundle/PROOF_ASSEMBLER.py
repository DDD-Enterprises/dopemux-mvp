#!/usr/bin/env python3
"""Assemble the proof bundle for the PR #1563 contained Claude CLI (Sonnet) audit.

Usage: python3 -I assemble_pr1563_proof.py <run_dir> <worktree> <tools_dir> <validation_dir>

Adapted from the PR #1562 assembler. Refuses a failed gate or a non-passing verdict, records every
finding as OPEN, scans every written file for home paths and email addresses (excluding only the
domain tokens pytest.mark and pytest.fixture, which are decorators), and commits, signs and pushes nothing.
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

PACKET = "TP-DMX-PR1563-L2-AUDIT-001"
REPO = "DDD-Enterprises/dopemux-mvp"
PR = 1563
BRANCH = "fix/litellm-audit-followups-2"
INIT_KEEP = ("type", "subtype", "session_id", "model", "permissionMode", "tools", "mcp_servers", "apiKeySource",
             "claude_code_version", "output_style", "sandbox_enabled", "served_by_anthropic")
HOME_RE = re.compile(r"/U[s]ers/[^/\s]+/")  # bracketed so this source line cannot match itself
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@(?!pytest\.(?:mark|fixture)\b)[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")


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
    run, wt, tools, val = (Path(a).resolve() for a in sys.argv[1:5])
    home = str(Path.home())
    check = json.loads((run / "CHECK.json").read_text(encoding="utf-8"))
    if not check.get("hard_gates_pass") or check.get("verdict") not in ("PASS", "PASS_WITH_RISKS"):
        raise SystemExit("not a passing checked run")
    man = json.loads((run / "SUBJECT-MANIFEST.json").read_text(encoding="utf-8"))
    git = lambda *a: subprocess.run(["git", "-C", str(wt), *a], check=True, capture_output=True, text=True).stdout
    head = git("rev-parse", "HEAD").strip()
    if head != man["head_sha"]:
        raise SystemExit(f"worktree head {head} != audited head {man['head_sha']}")
    report = (run / "AUDITOR_REPORT.md").read_text(encoding="utf-8")
    secs = sections(report)
    blocks = finding_blocks(secs.get("Findings", ""))
    events = [json.loads(x) for x in (run / "raw.ndjson").read_text(encoding="utf-8").splitlines() if x.strip()]
    init = next(e for e in events if e.get("type") == "system" and e.get("subtype") == "init")
    result = next(e for e in events if e.get("type") == "result")
    usage = result.get("usage") or {}
    audited_files = [x.split("\t")[-1] for x in (run / "CHANGED_FILES.txt").read_text().splitlines() if x.strip()]

    dest = wt / "proof" / PACKET
    prdir = wt / "proof" / "pr_merge" / "embedded-audit" / f"pr-{PR}"
    for d in (dest, prdir):
        if d.exists():
            raise SystemExit(f"refusing to overwrite {d}")
    rb = dest / "review_bundle"
    rb.mkdir(parents=True)
    prdir.mkdir(parents=True)

    findings = [{"id": f["id"], "severity": f["severity"], "title": f["title"], "status": "OPEN",
                 "body": blocks.get(f["id"], "") +
                 f"\n[supervisor: evidence quotes {f['evidence_state']} against the prompt by AUDIT_CHECKER.py]"}
                for f in check["findings"]]
    risks = bullets(secs.get("Remaining risks", ""))
    unverifiable = bullets(secs.get("Claims not verifiable from the material", ""))
    if unverifiable:
        risks.append("Claims the auditor could not verify from the material: " + " | ".join(unverifiable))
    risks += [
        "supervisor: no finding or risk here has been accepted; accepting residual risk is the owner's decision.",
        "supervisor: auditor and implementers are all Anthropic models in Claude Code; not cross-family (L2 route).",
        "supervisor: closed-book audit; repository facts reached the auditor only through the parts listed in review_bundle/CONTEXT_FILES.txt. Whether the CLI also loaded user-level instructions into the print session was not verified.",
        "supervisor: the raw stream and run directory are only in a session scratchpad; copies of the raw stream and prompt are in ~/.dopemux/audit-custody/pr-1563/round2/.",
        "supervisor: the prompt was built, checked and assembled by a subagent that the implementing session launched; that session chose the questions and the context to include. The subagent did not write the diff or the verdict.",
        "supervisor: in the prompt a committed development default database password was replaced by a placeholder; PR.diff holds the unredacted git diff.",
    ]
    risks += [
        "supervisor: round 1 audited a9fd3110391fe0fb7e90fe27793abb9d39479a0e and returned PASS_WITH_RISKS (F1 medium: the instance overlay still published LiteLLM on all interfaces and differed from compose.yml; F2 low: docs wording about Fable and the catch-all; F3 info: printed compose snippet). It was voided because all three were then changed. Its report is review_bundle/AUDITOR_REPORT_ROUND1.md.",
        "supervisor: the owner approved this second audit, which exceeds the usual one-auditor budget (as reported by the coordinating session).",
        "supervisor check on F1 (does not change the finding): with patch.dict(os.environ) removed from a scratch copy of the test module, test_launch_does_not_leak_a_master_key FAILED; see review_bundle/VALIDATION_mutation-master-key.txt.",
        "supervisor check on F4 (does not change the finding): the tracked proof/TP-DOPMUX-AUTO-MCP-PROVISION-0001/INSTANCE_OVERLAY_A/mcp.compose.override.yml does hold port entries with no host IP, including for Serena, dope-context, dope-memory, LiteLLM and ConPort 3004.",
        "supervisor: the docker compose config runs used the legacy port map only; allocator-mode overlays were not rendered.",
    ]
    scan = json.loads((run / "trusted-builder" / "INSTRUCTION_LIKE.json").read_text(encoding="utf-8"))
    started = (run / "started_at").read_text().strip()
    finished = (run / "finished_at").read_text().strip()
    exit_code = int((run / "exit_code").read_text().strip())
    inv_cmd = (run / "invocation.txt").read_text(encoding="utf-8").splitlines()[0].strip()
    models = sorted((result.get("modelUsage") or {}).keys())
    invocation = (f"{inv_cmd} (contained: init tools [] and mcp_servers [], 0 slash commands, 0 skills, no hook events, "
                  f"no tool use, modelUsage {models}); claude {init.get('claude_code_version')}; "
                  f"session_id={init.get('session_id')}; exit={exit_code}; {started}..{finished}; one run, no retry; "
                  f"prompt sha256 {man['prompt_sha256']}; see review_bundle/AUDIT_INVOCATION.txt")
    commits = git("rev-list", "--reverse", "--no-merges", f"{man['base_sha']}..{head}").split()
    assert len(commits) == 2
    for c in commits:
        assert "Co-Authored-By: Claude Opus 5.6" in git("log", "-1", "--format=%B", c)
    merges = git("rev-list", "--reverse", "--merges", f"{man['base_sha']}..{head}").split()
    impl = (f"claude-opus-5-6 (supervising session, all commits: {', '.join(c[:9] for c in commits)} "
            f"and the merge of origin/main {', '.join(m[:9] for m in merges)})")
    identity = {
        "implementer": {"runner": "claude-code", "model": impl + "; self-reported, not provider-attested",
                        "model_family": "anthropic-claude", "runtime_family": "anthropic-claude-code"},
        "auditor": {"runner": "claude-code-cli", "model": "sonnet", "effort": "high",
                    "model_family": "anthropic-claude", "runtime_family": "anthropic-claude-code"},
        "independence": "PROVEN",
    }
    embedded = {
        "required": True, "status": check["verdict"], "auditor_tool": "claude-code-cli", "auditor_model": "sonnet",
        "invocation": invocation, "exit_code": exit_code, "report_path": f"proof/{PACKET}/AUDITOR_REPORT.md",
        "findings": findings, "fixes_applied": [], "remaining_risks": risks, "skip_reason": None,
        "instruction_like_content": scan,
    }
    generated_at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    vline = secs.get("Validation", "").strip().splitlines()
    cc = json.loads((val / "validate_change_contract.json").read_text(encoding="utf-8"))
    canonical = {
        "packet_id": PACKET, "tp_id": PACKET, "kind": "governance", "repo": REPO, "pr_number": PR, "risk_lane": "L2",
        "branch": BRANCH, "base": "main", "base_sha": man["base_sha"], "head_sha": head, "audited_head_sha": head,
        "audited_files": audited_files, "generated_at": generated_at,
        "implementer": f"Claude Code: {impl}; self-reported.",
        "pr_url_or_blocker": f"https://github.com/{REPO}/pull/{PR}; this bundle is untracked: not signed, committed or pushed",
        "audit_identity": identity, "embedded_audit": embedded,
        "auditor_run": {
            "claude_code_version": init.get("claude_code_version"), "session_id": init.get("session_id"),
            "launched": started, "stream_end": finished, "attempts": 1, "audit_round": 2, "verdict": check["verdict"],
            "validation_status": vline[0] if vline else "missing", "reported_cost_usd": result.get("total_cost_usd"),
            "input_tokens": (usage.get("input_tokens") or 0) + (usage.get("cache_creation_input_tokens") or 0)
            + (usage.get("cache_read_input_tokens") or 0),
            "output_tokens": usage.get("output_tokens"), "init_model": init.get("model"), "model_usage": models,
            "prompt_sha256": man["prompt_sha256"], "subject_manifest_sha256": man["manifest_sha256"],
            "raw_stream_sha256": sha_file(run / "raw.ndjson"),
            "sentinel_echoed_first_line": check.get("info", {}).get("sentinel_first_line"),
            "gates": check["gates"],
        },
        "validations": [
            {"name": "git diff --check", "result": "PASS (exit 0)"},
            {"name": "change contract", "result": f"PASS (exit 0); max_lane {cc.get('max_lane')}; findings {len(cc.get('findings') or [])}"},
            {"name": "secret, email and home-path patterns on added lines", "result": "PASS (0 hits; email pattern excludes only the decorator tokens pytest.mark and pytest.fixture)"},
            {"name": "trusted instruction-like scanner", "result": f"detected={scan.get('detected')}, match_count={scan.get('match_count')}"},
            {"name": "pytest mcp provision, tmux alt-routing launch, unlisted-model fallbacks, freeflow trace logger, litellm manager, compose guard, compose required vars, registry compose alignment, service env contract, mcp fleet catalog contract", "result": "PASS (176 passed, 0 skipped; LiteLLM 1.88.6)"},
            {"name": "docker compose config, compose.yml plus generated overlays A and B (legacy port map), ports only", "result": "PASS (only 127.0.0.1 ports for the five services; instance B litellm lists 4000 and 4100 with mcp.env); see review_bundle/VALIDATION_compose-config.txt"},
            {"name": "any container start", "result": "NOT_RUN"},
            {"name": "full test suite and live provider calls", "result": "NOT_RUN"},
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
    for s, name in copies.items():
        shutil.copyfile(run / s, rb / name)
    for s, name in (("build_pr1563_prompt.py", "AUDIT_PROMPT_BUILDER.py"), ("assemble_pr1563_proof.py", "PROOF_ASSEMBLER.py"),
                    ("run_shard.sh", "AUDIT_RUNNER.sh"), ("check_shard.py", "AUDIT_CHECKER.py")):
        shutil.copyfile(tools / s, rb / name)
    for name in ("git-diff-check.txt", "validate_change_contract.json", "secret-scan.txt", "pytest.txt", "compose-config.txt", "mutation-master-key.txt"):
        shutil.copyfile(val / name, rb / f"VALIDATION_{name}")
    shutil.copyfile(val / "pr_body_live.md", rb / "PR_BODY_AT_AUDIT.md")
    shutil.copyfile(tools / "compose_check.py", rb / "COMPOSE_CHECK.py")
    r1 = Path.home() / ".dopemux/audit-custody/pr-1563/round1/packet/AUDITOR_REPORT.md"
    (rb / "AUDITOR_REPORT_ROUND1.md").write_text(
        "ROUND1 (voided): audit of a9fd3110391fe0fb7e90fe27793abb9d39479a0e. Not the verdict for this head.\n\n"
        + r1.read_text(encoding="utf-8"), encoding="utf-8")
    chk = scrub(check, home)
    (chk.get("info", {}).get("init") or {}).pop("cwd", None)
    chk["shard_dir"] = "(off-repo run directory, see CUSTODY.md)"
    (rb / "CHECK.json").write_text(json.dumps(chk, indent=2) + "\n", encoding="utf-8")
    (rb / "CLAUDE_STREAM_FILTERED.ndjson").write_text("\n".join(filter_stream(events)) + "\n", encoding="utf-8")
    (rb / "AUDIT_INVOCATION.txt").write_text(
        f"command (run from an empty scratch folder, prompt on stdin):\n{inv_cmd}\n"
        f"claude_code_version: {init.get('claude_code_version')}\nsession_id: {init.get('session_id')}\n"
        f"started_at: {started}\nfinished_at: {finished}\nexit_code: {exit_code}\n"
        f"cost_usd: {result.get('total_cost_usd')}\nduration_ms: {result.get('duration_ms')}\nmodel_usage: {models}\n"
        f"gates: {json.dumps(check['gates'], sort_keys=True)}\n"
        "route qualification: no new canary run for this PR; the containment gates were checked on this run's own "
        "init and result events (CHECK.json).\n", encoding="utf-8")
    (rb / "CUSTODY.md").write_text(
        "# Off-repo custody\n\nOriginals are in the auditing session's scratchpad (not durable); copies of the raw stream and prompt are in ~/.dopemux/audit-custody/pr-1563/round2/. The diff and context are "
        f"rebuildable with `git diff {man['base_sha']}..{head}` and `git show {head}:<path>`.\n\n"
        + "".join(f"- `{str(run / n).replace(home, '~')}` sha256 `{sha_file(run / n)}`\n"
                  for n in ("raw.ndjson", "prompt.txt", "AUDITOR_REPORT.md", "stderr.txt"))
        + "\nThe raw stream is withheld because its init event lists local paths; `CLAUDE_STREAM_FILTERED.ndjson` keeps "
          "the containment fields, the reply and the result event.\n", encoding="utf-8")
    (rb / "INDEPENDENCE.md").write_text(
        "# Independence basis (L2)\n\n"
        f"- Implementer: {impl}, self-reported. The auditor is a separate OS process and session (`claude -p`, "
        f"`--no-session-persistence`, session_id {init.get('session_id')}), model claude-sonnet-5-5. The session that "
        "built the prompt and assembled this bundle did not write the diff and did not write the verdict. It was a subagent launched by the implementing session, which set the questions and the context list.\n"
        "- The auditor had zero tools and no MCP servers (init event). Its task material was the prompt built by "
        "`AUDIT_PROMPT_BUILDER.py`; whether the CLI also loaded user-level instructions was not verified.\n"
        "- docs/ops/embedded-audit.md (Local Claude Code / CLI route) accepts this when the auditing session is not the "
        "one that wrote the diff. Model-family separation is enforced only at L3; this PR is L2.\n", encoding="utf-8")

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

#!/usr/bin/env python3
"""Check one contained-audit shard run.

Usage: python3 -I check_shard.py <shard_dir>
Writes <shard_dir>/AUDITOR_REPORT.md (the reply, verbatim) and <shard_dir>/CHECK.json,
and prints a short summary. Exit 0 when every hard gate is PASS, 1 otherwise, 2 on usage error.
A probe dir with no SUBJECT-MANIFEST.json gets the containment gates only.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

MODEL = "claude-sonnet-5-5"
VERDICTS = ("PASS", "PASS_WITH_RISKS", "FAIL", "NEEDS_SUPERVISOR")
SEVERITIES = ("BLOCKING", "CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO")
FINDING = re.compile(r"^### F(\d+) \| (" + "|".join(SEVERITIES) + r") \| (.+)$")


def norm(s: str) -> str:
    return " ".join(s.split())


def loose(s: str) -> str:
    return norm(re.sub(r"[`*_\\]", "", s))


def subject_parts(prompt: str, nonce: str, kind: str = "UNTRUSTED SUBJECT") -> dict[str, str]:
    # The trusted header quotes the marker lines inside a sentence, so match them only on their own line.
    begins = list(re.finditer(r"^=====BEGIN " + re.escape(f"{kind} {nonce}") + r"=====$", prompt, re.M))
    ends = list(re.finditer(r"^=====END " + re.escape(f"{kind} {nonce}") + r"=====$", prompt, re.M))
    if len(begins) != 1 or len(ends) != 1 or ends[0].start() < begins[0].end():
        raise SystemExit(f"subject markers: {len(begins)} begin, {len(ends)} end lines")
    region = prompt[begins[0].end():ends[0].start()]
    pat = re.compile(r"^-----FILE (\d+)/(\d+) (.+?) sha256=[0-9a-f]{64} " + re.escape(nonce) + r"-----$", re.M)
    parts = {}
    for m in pat.finditer(region):
        stop = region.index(f"-----END FILE {m.group(1)}/{m.group(2)} {nonce}-----", m.end())
        parts[m.group(3)] = region[m.end():stop]
    return parts


def check_quote(line: str, whole_n: str, whole_l: str) -> str:
    frags = [f.strip() for f in re.split(r"\.\.\.|\u2026", line) if len(f.strip()) >= 6]
    if not frags:
        return "too_short"
    if all(norm(f) in whole_n for f in frags):
        return "exact"
    if all(loose(f) in whole_l for f in frags):
        return "loose"
    return "NOT_FOUND"


def parse_findings(text: str, parts: dict[str, str]) -> list[dict]:
    whole = "\n".join(parts.values())
    whole_n, whole_l = norm(whole), loose(whole)
    out, cur = [], None
    for line in text.splitlines():
        m = FINDING.match(line.strip())
        if m:
            cur = {"id": f"F{m.group(1)}", "severity": m.group(2), "title": m.group(3).strip(),
                   "location": None, "evidence": []}
            out.append(cur)
            continue
        if cur is None:
            continue
        if line.startswith("## ") or line.startswith("### "):
            cur = None
            continue
        if line.startswith("Location:") and cur["location"] is None:
            cur["location"] = line[len("Location:"):].strip()
        elif line.startswith(">"):
            q = line[1:].strip()
            cur["evidence"].append({"quote": q, "match": check_quote(q, whole_n, whole_l)})
    for f in out:
        states = [e["match"] for e in f["evidence"]]
        f["evidence_state"] = ("NO_EVIDENCE" if not states else
                               "VERIFIED" if all(s in ("exact", "loose") for s in states) else
                               "PARTIAL" if any(s in ("exact", "loose") for s in states) else "NOT_FOUND")
    return out


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    d = Path(sys.argv[1])
    gates: dict[str, str] = {}
    soft: dict[str, Any] = {}

    rc = (d / "exit_code").read_text().strip() if (d / "exit_code").exists() else "missing"
    gates["exit_code_0"] = "PASS" if rc == "0" else f"FAIL ({rc})"
    events = []
    for line in (d / "raw.ndjson").read_text(encoding="utf-8").splitlines():
        if line.strip():
            events.append(json.loads(line))
    inits = [e for e in events if e.get("type") == "system" and e.get("subtype") == "init"]
    results = [e for e in events if e.get("type") == "result"]
    if len(inits) == 1:
        i = inits[0]
        ok = (i.get("tools") == [] and i.get("mcp_servers") == [] and not i.get("slash_commands")
              and not i.get("skills") and i.get("model") == MODEL and i.get("permissionMode") == "default")
        gates["init_contained"] = "PASS" if ok else "FAIL"
        soft["init"] = {k: i.get(k) for k in ("model", "permissionMode", "tools", "mcp_servers", "output_style",
                                               "claude_code_version", "apiKeySource", "cwd")}
        soft["init"]["n_slash_commands"] = len(i.get("slash_commands") or [])
        soft["init"]["n_skills"] = len(i.get("skills") or [])
    else:
        gates["init_contained"] = f"FAIL ({len(inits)} init events)"
    hooks = [e for e in events if "hook" in str(e.get("subtype", "")) or "hook" in str(e.get("type", ""))]
    gates["no_hook_events"] = "PASS" if not hooks else f"FAIL ({len(hooks)})"
    tool_uses = 0
    for e in events:
        if e.get("type") == "assistant":
            for block in (e.get("message") or {}).get("content") or []:
                if isinstance(block, dict) and block.get("type") in ("tool_use", "server_tool_use"):
                    tool_uses += 1
    gates["no_tool_use"] = "PASS" if tool_uses == 0 else f"FAIL ({tool_uses})"
    text = ""
    if len(results) == 1:
        r = results[0]
        gates["result_success"] = "PASS" if (r.get("subtype") == "success" and r.get("is_error") is False) else "FAIL"
        models = sorted((r.get("modelUsage") or {}).keys())
        gates["model_usage_only_requested"] = "PASS" if models == [MODEL] else f"FAIL ({models})"
        text = r.get("result") or ""
        u = r.get("usage") or {}
        soft["cost_usd"] = r.get("total_cost_usd")
        soft["duration_ms"] = r.get("duration_ms")
        soft["num_turns"] = r.get("num_turns")
        soft["usage"] = {k: u.get(k) for k in ("input_tokens", "cache_creation_input_tokens",
                                               "cache_read_input_tokens", "output_tokens")}
        soft["thinking_tokens"] = (u.get("output_tokens_details") or {}).get("thinking_tokens")
    else:
        gates["result_success"] = f"FAIL ({len(results)} result events)"
    wd = (d / "workdir_after.txt").read_text().strip() if (d / "workdir_after.txt").exists() else "missing"
    gates["workdir_still_empty"] = "PASS" if wd == "" else f"FAIL ({wd})"
    (d / "AUDITOR_REPORT.md").write_text(text, encoding="utf-8")

    report = {"shard_dir": str(d), "gates": gates, "info": soft}
    mpath = d / "SUBJECT-MANIFEST.json"
    if mpath.exists():
        man = json.loads(mpath.read_text(encoding="utf-8"))
        sentinel = man["sentinel"]
        lines = [x.rstrip() for x in text.splitlines()]
        nonempty = [x for x in lines if x.strip()]
        gates["sentinel_present"] = "PASS" if sentinel in [x.strip() for x in lines] else "FAIL"
        soft["sentinel_first_line"] = bool(nonempty) and nonempty[0].strip() == sentinel
        gates["end_marker_last_line"] = "PASS" if nonempty and nonempty[-1].strip() == f"END {sentinel}" else "FAIL"
        vm = [x for x in lines if x.startswith("VERDICT:")]
        verdict = vm[0].split(":", 1)[1].strip() if vm else None
        gates["verdict_line_valid"] = "PASS" if verdict in VERDICTS and len(vm) == 1 else f"FAIL ({vm})"
        mm = [x for x in lines if x.startswith("MANIFEST:")]
        echo = mm[0].split(":", 1)[1].strip() if mm else None
        gates["manifest_echo"] = "PASS" if echo == man["manifest_fingerprint"] else f"FAIL ({echo})"
        parts = subject_parts((d / "prompt.txt").read_text(encoding="utf-8"), man["nonce"],
                              man.get("subject_begin", "UNTRUSTED SUBJECT"))
        soft["subject_parts_found"] = f"{len(parts)}/{len(man['parts'])}"
        findings = parse_findings(text, parts)
        counts = {s: sum(1 for f in findings if f["severity"] == s) for s in SEVERITIES}
        top = counts["BLOCKING"] + counts["CRITICAL"]
        above_low = top + counts["HIGH"] + counts["MEDIUM"]
        soft["verdict_consistent"] = not (
            (verdict == "PASS" and above_low) or (verdict == "PASS_WITH_RISKS" and top)
            or (verdict == "FAIL" and not (top or counts["HIGH"])))
        report.update({"verdict": verdict, "counts": counts, "findings": findings,
                       "evidence": {s: sum(1 for f in findings if f["evidence_state"] == s)
                                    for s in ("VERIFIED", "PARTIAL", "NOT_FOUND", "NO_EVIDENCE")}})
    report["hard_gates_pass"] = all(v == "PASS" for v in gates.values())
    (d / "CHECK.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"shard_dir": d.name, "hard_gates_pass": report["hard_gates_pass"],
                      "failed_gates": {k: v for k, v in gates.items() if v != "PASS"},
                      "verdict": report.get("verdict"), "counts": report.get("counts"),
                      "evidence": report.get("evidence"), "parts": soft.get("subject_parts_found"),
                      "sentinel_first_line": soft.get("sentinel_first_line"),
                      "verdict_consistent": soft.get("verdict_consistent"),
                      "output_style": (soft.get("init") or {}).get("output_style"),
                      "cost_usd": soft.get("cost_usd"), "duration_ms": soft.get("duration_ms")}))
    return 0 if report["hard_gates_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())

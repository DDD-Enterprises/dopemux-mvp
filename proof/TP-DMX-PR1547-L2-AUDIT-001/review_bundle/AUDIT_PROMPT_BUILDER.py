"""Build the contained-Grok L3 audit prompt for PR 1547 (K-5 fix, closes #1546).

usage: build_prompt.py <worktree> <out_dir>
Writes AUDIT_PROMPT.txt, PR.diff, CHANGED_FILES.txt, CONTEXT_FILES.txt, END_NONCE.txt into out_dir.
"""
import hashlib
import pathlib
import secrets
import subprocess
import sys

W = pathlib.Path(sys.argv[1])
OUT = pathlib.Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)
BASE = "0be7bba7883c7ed3decbc11218ad17b9752f2b02"  # origin/main, the #1533 merge commit


def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True).stdout


HEAD = git("rev-parse", "HEAD").decode().strip()
MB = git("merge-base", BASE, HEAD).decode().strip()
assert MB == "f8fb9ab53360482dab00369493a593fe81f6fa47", MB
assert git("rev-parse", f"{MB}^{{tree}}") == git("rev-parse", f"{BASE}^{{tree}}"), "main tree differs from merge-base tree"
assert git("rev-list", "--count", f"{MB}..{HEAD}").decode().strip() == "1"
diff = git("diff", f"{MB}..{HEAD}")
assert diff == git("diff", f"{BASE}..{HEAD}")
names = git("diff", "--name-status", f"{MB}..{HEAD}").decode()
paths = [l.split("\t")[-1] for l in names.splitlines() if l.strip()]
(OUT / "PR.diff").write_bytes(diff)
(OUT / "CHANGED_FILES.txt").write_text(names)
subject = hashlib.sha256(diff).hexdigest()
nonce = secrets.token_hex(12)
(OUT / "END_NONCE.txt").write_text(nonce + "\n")

# Read-only context at the frozen head: (path, first_line, last_line) ; None = whole file
CONTEXT = [
    ("src/dopemux/mcp/launcher.py", None, None),
    ("src/dopemux/mcp/bridge_runtime.py", None, None),
    ("src/dopemux/mcp/http_stdio_bridge.py", None, None),
    ("src/dopemux/mcp/docker_runtime.py", None, None),
    ("compose.yml", 590, 630),
    ("tests/unit/test_mcp_bridge_runtime.py", 487, 498),
    ("proof/MACRO-DMX-RUNNER-MEMORY-2B-001-R2/AMENDMENT_41.md", None, None),
]
ctx_parts = []
ctx_index = []
for path, a, b in CONTEXT:
    blob = git("show", f"{HEAD}:{path}")
    text = blob.decode()
    if a is not None:
        lines = text.splitlines(keepends=True)
        text = "".join(lines[a - 1:b])
        label = f"{path} lines {a}-{b}"
    else:
        label = f"{path} (whole file)"
    sha = hashlib.sha256(text.encode()).hexdigest()
    ctx_index.append(f"{label}\tsha256 {sha}\t{len(text.encode())} bytes")
    ctx_parts.append(f"\n===== CONTEXT: {label} (at head {HEAD[:9]})\n{text}\n===== END CONTEXT: {path}\n")
(OUT / "CONTEXT_FILES.txt").write_text("\n".join(ctx_index) + "\n")

FORMAT = f"""OUTPUT FORMAT
Return exactly one JSON object and nothing else:
{{
  "verdict": "PASS" | "PASS_WITH_RISKS" | "FAIL",
  "subject_sha256": "{subject}",
  "head": "{HEAD}",
  "end_nonce": "<the value printed on the last line of this message, after END_NONCE>",
  "findings": [
    {{"id": "L-1", "severity": "HIGH|MEDIUM|LOW|INFO", "file": "path", "line_or_hunk": "...", "quote": "exact short quote from PR.diff or a CONTEXT block", "problem": "...", "failure_scenario": "concrete inputs/state -> wrong result", "fix": "...", "blocking": true|false}}
  ],
  "checks": {{"1": "PASS|FAIL|UNKNOWN + one sentence", "2": "...", "3": "...", "4": "...", "5": "...", "6": "...", "7": "..."}},
  "coverage": {{
    "code_files_reviewed": ["every path from CHANGED FILES whose hunks you actually read"],
    "code_files_not_reviewed": ["every changed path you did not read, or []"],
    "context_reviewed": "ALL | PARTIAL (say which) | NONE"
  }},
  "auditor_model": "your model id"
}}
FAIL only for a blocking problem: the fix does not stop an ingestion-enabled dope-memory from being started under the API-only policy, a gate fails open where it must fail closed, a token or secret can leak, or the change breaks the existing `mcp launch` path or the accepted warm-sidecar contract. Every finding must quote text from PR.diff or a CONTEXT block.
"""

header = f"""INDEPENDENT EMBEDDED AUDIT - PR 1547, dopemux-mvp: the bridge honours the API-only policy before it starts dope-memory (K-5, closes issue #1546)

You are the one independent auditor for this pull request. You have no tools. Everything you may rely on is in this message. Do not ask questions; answer once, in the format given here and repeated at the end. Read all of the message. Its last line carries a nonce you must echo back, which proves you received the whole message.

SUBJECT
Pull request 1547, frozen head commit {HEAD}, base {BASE} (origin/main, the merge commit of PR 1533). The branch is one commit on top of {MB} (PR 1533's head), which is the merge-base with main; main's merge commit has the identical tree, so the diff against either is the same. The audit subject is the whole pull request: PR.diff below (sha256 {subject}), {len(paths)} changed files. Lane: L3 (src/dopemux/mcp/launcher.py). After the diff come read-only CONTEXT blocks: unchanged code at the same head that the fix interacts with. They are context for judging the diff, not part of the subject, but report a problem in them if the fix depends on it.

PROVENANCE
- Implementer: Claude Code (Anthropic, Claude Opus team lead). No xAI model wrote any of this code.
- You are xAI Grok, a different model family. The Codex review bot on GitHub reviewed this head and reported no findings; that is advisory and not an audit.

THE DEFECT BEING FIXED (K-5, found by the Codex review bot on PR 1533 and accepted there as an open risk in Amendment 41)
The stdio bridge (`http_stdio_bridge._run_streamable`) enters `launcher.bridge_backend()`, which calls `ensure_backend()`. If the target worktree's dope-memory sidecar was stopped, `ensure_backend` started it. compose.yml sets `ENABLE_EVENTBUS=true` for dope-memory, and the sidecar override in docker_runtime only changes that when the target `.envrc.dopemux-mcp` sets `DOPE_MEMORY_EVENTBUS_ENABLED`. Only afterwards did `bridge_runtime.runtime_session().qualify()` check the policy `DOPEMUX_MCP_BRIDGE_REQUIRE_API_ONLY=true` and raise `BRIDGE_POLICY_CONFLICT`. That refusal only detaches the bridge, so a sidecar with event ingestion on was left running although the caller required API-only.

THE FIX (as the implementer describes it; verify, do not trust)
- `bridge_backend()` reads the policy first via `_bridge_api_only()`: only the literal strings `true` and `false` are accepted, anything else raises `BRIDGE_POLICY_INVALID` before ensure or attach; the policy applies to dope-memory only.
- `ensure_backend(..., api_only=True)` refuses a cold start unless the target envrc sets `DOPE_MEMORY_EVENTBUS_ENABLED=false`, raising `BRIDGE_POLICY_CONFLICT` after the warm checks under the instance lock and before the image build or any lifecycle call.
- A warm (already running) sidecar is left to the existing runtime checks, to keep the accepted contract `test_bridge_policy_accepts_proved_false_without_envrc_mode` (CONTEXT block): a running sidecar proven API-only by its /health is accepted even without the envrc flag.
- `mcp launch` never passes `api_only`, so its behaviour is unchanged. The `bridge_backend` signature is unchanged.

VALIDATION ALREADY RUN (by the implementer; you cannot re-run it)
- TDD: 14 new tests, 13 failed and 1 passed before the fix; 14 passed after.
- Related suites (runner_memory_2b, test_mcp_bridge_runtime, test_mcp_launcher, test_mcp_runtime_launcher, test_mcp_launcher_render, the 2A bridge suite, the architecture catalog contract): 1324 passed.
- Full local `make test` at this head: 23 failed, 11,227 passed, 32 skipped, 3 errors; no new failure against main except the K-3 guard inherited from PR 1533 (test_live_catalog_files_are_untouched_by_this_packet), which fails by design.
- flake8 on the touched files: clean. mypy on launcher.py: one error that predates this PR and is outside the changed lines (an unused `type: ignore` on the psutil import).
- GitHub CI on this head: all checks pass or are skipped except the two that wait for this audit (independent embedded audit, PR Steward final readiness).
- Not run: repo-wide `make lint` and `make type-check`.

WHAT TO CHECK
1. Does the fix close K-5? Trace every path by which the bridge can start, restart or recreate a dope-memory container with ingestion on while `DOPEMUX_MCP_BRIDGE_REQUIRE_API_ONLY=true` (cold start, a container that exists but is stopped, a recreate because of drift or image change, a race with another process under or outside the instance lock, the envrc value read at check time vs at start time). Are any left open?
2. Fail-closed: malformed, empty or differently-cased policy values; a missing or unreadable envrc; an envrc value other than literal true/false for `DOPE_MEMORY_EVENTBUS_ENABLED`. Does every refusal happen before anything is started, before a token is read and before any request is sent?
3. Consistency with the runtime check: is `_bridge_api_only` consistent with how `bridge_runtime` parses the same policy (`API_ONLY_POLICY`)? Can the two disagree so that one accepts what the other refuses in a way that matters?
4. Scope and compatibility: `mcp launch` and other callers of `ensure_backend` are unchanged; conport and other services are unaffected; the warm-sidecar contract still holds; error codes and messages are accurate and leak no secret, token or home path.
5. Tests: do the new tests exercise the real `bridge_backend` and `ensure_backend` logic (not only mocks of it), would they fail if the check were removed or moved after the start, and are they independent of the caller's environment and suite order?
6. Is anything in the diff wrong, misleading or risky (docstrings, messages, naming)?
7. Anything else, including in the CONTEXT blocks where the fix depends on them.

"""

parts = [
    header, FORMAT,
    "\n===== CHANGED FILES (git diff --name-status)\n", names,
    "\n===== PR.diff\n", diff.decode(), "\n===== END OF PR.diff\n",
    "\n===== CONTEXT INDEX\n", "\n".join(ctx_index), "\n",
    *ctx_parts,
    "\nREMINDER: answer with the single JSON object described above.\n\n", FORMAT,
    f"\nEND_NONCE {nonce}\n",
]
text = "".join(parts)
(OUT / "AUDIT_PROMPT.txt").write_text(text)
assert diff.decode() in text
print("HEAD", HEAD)
print("SUBJECT", subject)
print("FILES", len(paths))
print("PROMPT_BYTES", len(text.encode()))
print("PROMPT_SHA256", hashlib.sha256(text.encode()).hexdigest())

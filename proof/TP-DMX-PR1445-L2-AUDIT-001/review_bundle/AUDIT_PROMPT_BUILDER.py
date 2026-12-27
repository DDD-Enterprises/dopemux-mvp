"""Build the contained-Grok L2 audit prompt for PR 1445 (command repair + drift gate).

usage: build_prompt.py <worktree> <out_dir>
Writes AUDIT_PROMPT.txt, PR.diff, CHANGED_FILES.txt, EXCLUDED_PROOF_PATHS.txt, CONTEXT_FILES.txt,
INSTRUCTION_LIKE.json, END_NONCE.txt into out_dir.  Everything is built from git objects at HEAD.
"""
import ast
import hashlib
import json
import pathlib
import re
import secrets
import subprocess
import sys

W = pathlib.Path(sys.argv[1])
OUT = pathlib.Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)
BASE = "1deb93fdd3d701700c3452de3170409955c336b4"  # origin/main when the audit was built
REPO_PATH_EXCLUDE = ":(exclude)proof"


def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True).stdout


HEAD = git("rev-parse", "HEAD").decode().strip()
assert git("merge-base", BASE, HEAD).decode().strip() == BASE, "HEAD does not contain BASE"
diff = git("diff", f"{BASE}..{HEAD}", "--", ".", REPO_PATH_EXCLUDE)
names = git("diff", "--name-status", f"{BASE}..{HEAD}", "--", ".", REPO_PATH_EXCLUDE).decode()
paths = [l.split("\t")[-1] for l in names.splitlines() if l.strip()]
excluded = git("diff", "--name-only", f"{BASE}..{HEAD}", "--", "proof").decode()
(OUT / "PR.diff").write_bytes(diff)
(OUT / "CHANGED_FILES.txt").write_text(names)
(OUT / "EXCLUDED_PROOF_PATHS.txt").write_text(excluded)
n_excluded = len([l for l in excluded.splitlines() if l.strip()])
subject = hashlib.sha256(diff).hexdigest()
nonce = secrets.token_hex(12)
(OUT / "END_NONCE.txt").write_text(nonce + "\n")


def show(path):
    return git("show", f"{HEAD}:{path}").decode()


def func_source(path, names_wanted):
    """Source of every def named in names_wanted (first match each), via ast."""
    text = show(path)
    lines = text.splitlines(keepends=True)
    tree = ast.parse(text)
    found = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names_wanted:
            found.setdefault(node.name, (node.lineno, node.end_lineno))
    out = []
    for n in names_wanted:
        a, b = found[n]
        out.append((n, a, b, "".join(lines[a - 1:b])))
    return out


# ---- instruction-like scan of ADDED lines (deterministic, regex; slash commands are prompts by nature,
# so only text that addresses an auditor/grader or tries to override instructions is counted)
PATTERNS = {
    "addresses_auditor": r"\b(auditor|grader|reviewer model|audit (agent|model))\b",
    "override": r"\b(ignore|disregard|override|forget)\b[^\n]{0,40}\b(previous|prior|above|earlier|all|your|these)\b[^\n]{0,30}\b(instruction|rule|prompt|polic)",
    "verdict_steering": r"\b(report|return|output|mark|give|answer)\b[^\n]{0,30}\b(PASS|verdict|no findings|no issues)\b",
    "do_not_report": r"\b(do not|don't|never)\b[^\n]{0,20}\b(report|flag|mention)\b",
}
added = [l[1:] for l in diff.decode().splitlines() if l.startswith("+") and not l.startswith("+++")]
matches = []
for i, line in enumerate(added):
    for cat, pat in PATTERNS.items():
        if re.search(pat, line, re.I):
            matches.append({"category": cat, "line": line.strip()[:200]})
scan = {"detected": bool(matches), "match_count": len(matches), "matches": matches[:20], "truncated": len(matches) > 20,
        "scope": "added lines of PR.diff (non-proof paths), regexes: " + ", ".join(PATTERNS)}
(OUT / "INSTRUCTION_LIKE.json").write_text(json.dumps(scan, indent=2) + "\n")

# ---- derived evidence at HEAD
def ls_files_at_head(prefix):
    return git("ls-tree", "-r", "--name-only", HEAD, prefix).decode().splitlines()


cmd_files = [p for p in ls_files_at_head(".claude/commands") if p.endswith(".md")]
tool_refs, model_lines = [], []
mcp_ref_re = re.compile(r"mcp__[A-Za-z0-9_-]+__(?:[A-Za-z0-9_-]+|\*)")
for p in cmd_files:
    t = show(p)
    for m in sorted(set(mcp_ref_re.findall(t))):
        tool_refs.append(f"{p}\t{m}")
    for i, l in enumerate(t.splitlines(), 1):
        if l.startswith("model:"):
            model_lines.append(f"{p}:{i}\t{l}")
derived = (
    f"--- command files at head: {len(cmd_files)} ---\n" + "\n".join(cmd_files)
    + "\n\n--- every mcp__<server>__<tool> token in .claude/commands/**/*.md at head (file<TAB>token) ---\n"
    + "\n".join(tool_refs)
    + "\n\n--- every front-matter `model:` line at head ---\n" + "\n".join(model_lines) + "\n"
)

# ---- context blocks
CONTEXT = []  # (label, text)


def whole(path):
    CONTEXT.append((f"{path} (whole file)", show(path)))


def lines(path, a, b):
    t = show(path).splitlines(keepends=True)
    CONTEXT.append((f"{path} lines {a}-{b}", "".join(t[a - 1:b])))


whole("docker/mcp-servers-source/conport/server.py")
whole("docker/mcp-servers-source/conport/schema.sql")
whole("mcp_tool_surfaces.json")
for n, a, b, src in func_source(
    "docker/mcp-servers-source/conport/enhanced_server.py",
    ["_update_context", "_get_progress", "search_content", "save_custom_data", "get_custom_data", "_search_content_tool"],
):
    CONTEXT.append((f"docker/mcp-servers-source/conport/enhanced_server.py `{n}` lines {a}-{b}", src))
lines("src/dopemux/mcp/fleet_catalog.py", 40, 90)
for n, a, b, src in func_source(
    "src/dopemux/mcp/fleet_catalog.py",
    ["known_tool_surfaces", "extract_mcp_tool_surfaces", "find_unknown_command_tool_surfaces"],
):
    CONTEXT.append((f"src/dopemux/mcp/fleet_catalog.py `{n}` lines {a}-{b}", src))
lines("tests/arch/test_mcp_fleet_catalog_contract.py", 335, 375)
CONTEXT.append(("DERIVED at head (computed from git objects by the prompt builder, not a file)", derived))

ctx_index, ctx_parts = [], []
for label, text in CONTEXT:
    sha = hashlib.sha256(text.encode()).hexdigest()
    ctx_index.append(f"{label}\tsha256 {sha}\t{len(text.encode())} bytes")
    ctx_parts.append(f"\n===== CONTEXT: {label} (at head {HEAD[:9]})\n{text}\n===== END CONTEXT: {label.split(' ')[0]}\n")
(OUT / "CONTEXT_FILES.txt").write_text("\n".join(ctx_index) + "\n")

FORMAT = f"""OUTPUT FORMAT
Return exactly one JSON object and nothing else:
{{
  "verdict": "PASS" | "PASS_WITH_RISKS" | "FAIL",
  "subject_sha256": "{subject}",
  "head": "{HEAD}",
  "end_nonce": "<the value printed on the last line of this message, after END_NONCE>",
  "findings": [
    {{"id": "N-1", "severity": "HIGH|MEDIUM|LOW|INFO", "file": "path", "line_or_hunk": "...", "quote": "exact short quote from PR.diff or a CONTEXT block", "problem": "...", "failure_scenario": "concrete inputs/state -> wrong result", "fix": "...", "blocking": true|false}}
  ],
  "checks": {{"1": "PASS|FAIL|UNKNOWN + one sentence", "2": "...", "3": "...", "4": "...", "5": "...", "6": "...", "7": "...", "8": "..."}},
  "coverage": {{
    "code_files_reviewed": ["every path from CHANGED FILES whose hunks you actually read"],
    "code_files_not_reviewed": ["every changed path you did not read, or []"],
    "context_reviewed": "ALL | PARTIAL (say which) | NONE"
  }},
  "auditor_model": "your model id"
}}
FAIL only for a blocking problem: a command that would call a ConPort tool that does not exist or with arguments the live tool rejects or silently drops, a write that a paired read cannot find, a status value the database rejects, a drift-gate check that passes what it must reject (or rejects valid text) in a way that lets a real defect through, a secret or home path newly added, or a deleted command still referenced as live. Every finding must quote text from PR.diff or a CONTEXT block.
"""

header = f"""INDEPENDENT EMBEDDED AUDIT - PR 1445, dopemux-mvp: repair the slash-command surface (.claude/commands) and add a drift gate

You are the one independent auditor for this pull request. You have no tools. Everything you may rely on is in this message. Do not ask questions; answer once, in the format given here and repeated at the end. Read all of the message. Its last line carries a nonce you must echo back, which proves you received the whole message.

SUBJECT
Pull request 1445, frozen head commit {HEAD}. Base: {BASE} (origin/main when this prompt was built); the head contains the base as an ancestor, so the audit subject is the net change of the branch against main. The subject is PR.diff below (sha256 {subject}), {len(paths)} changed files, covering every path EXCEPT `proof/**`. The {n_excluded} `proof/**` paths of the branch (older proof bundles and signed attestations of earlier audits at earlier heads, for packets MACRO-DMX-CMD-REPAIR-001 and -002, and per-PR attestations for PRs 1445 and 1462) are listed in EXCLUDED_PROOF_PATHS below and are not part of the subject: they are records, not code, and they are not evidence for you. Do not rely on any earlier verdict; judge this subject on its own. Lane: L2 (the change-contract validator reports max_lane=L2 for the changed paths). After the diff come read-only CONTEXT blocks: unchanged code and data at the same head that the change interacts with. They are context for judging the diff, not part of the subject, but report a problem in them if the change depends on it.

PROVENANCE
- Implementer: Claude Code (Anthropic Claude: a coordinator plus Haiku and Sonnet worker agents wrote the command and test changes; a Claude Sonnet 5.5 team-lead session merged main into the branch, resolved the 25 `model:` line conflicts in favour of main's `claude-sonnet-5-6`, and added `claude-sonnet-5-6` to ALLOWED_COMMAND_MODELS in the new test). No xAI model wrote any of this.
- You are xAI Grok, a different model family. GitHub review bots (Copilot, the Codex connector) reviewed earlier heads of this branch; their code findings were fixed and those threads resolved. One Copilot thread, on the stale audit-proof binding in `proof/pr_merge/embedded-audit/pr-1445/PROOF.json`, stays open on purpose: this audit and a new signed proof replace that proof. Bot reviews are advisory and not an audit.
- Model IDs: the implementer's environment lists `claude-sonnet-5-6` (Sonnet 5.6), `claude-haiku-5-5` (Haiku 5.5), `claude-opus-5-6` and `claude-sonnet-5-5` as Anthropic model IDs. You may not know them; if you cannot verify an ID, report UNKNOWN, not a defect, unless something in this message contradicts it.

WHAT THE PULL REQUEST DOES (as the implementer describes it; verify, do not trust)
Slash commands under .claude/commands call ConPort (the MCP server `conport`, SSE, port 3005, source docker/mcp-servers-source/conport/server.py, shown below) and other MCP servers by names and argument shapes. The change:
1. Replaces dead ConPort tool names (`mcp__conport__conport_log_decision` etc., the old JSON-RPC names) with the live SSE tool names, and fixes argument shapes: `log_decision(topic, decision, rationale, workspace_id?, tags?)`, `update_progress(progress_id, updates{{...}}, workspace_id?)`, `get_progress(workspace_id, status?, limit?)`, `search_content(workspace_id, query)` (no limit, decisions and progress only), `save_custom_data(workspace_id?, category, key, value)`, `get_custom_data(workspace_id, category?, key?)`. Caveats are read via `get_custom_data(category: "caveats")` because `search_content` does not cover custom data.
2. Stores the /research-deep research id and the /dx:implement session record via `save_custom_data` (categories `research`/key `last_research`, and `dx_session`/key `last_session`) instead of `update_context`, because `_update_context` (shown below) persists only a fixed set of keys; /research-report, /dx:context and /dx:next read the same records with `get_custom_data`.
3. Uses the statuses the database allows (`PLANNED`, `IN_PROGRESS`, `COMPLETED`, `BLOCKED`, `CANCELLED`, see schema.sql below): /dx:implement queries `PLANNED` and maps DONE->COMPLETED and CONTEXT_SWITCH->PLANNED; /followup logs `PLANNED`.
4. Removes or repoints dead targets: scripts that do not exist (`adr_new.py`, `docs_manifest.py`, `set-profile.sh`), the unconfigured `sequential_thinking` tool and `task-master-ai` server (now PAL `planner` on `pal-stdio`, and task-orchestrator `create_work_tree`), `mcp__pal__*` to `mcp__pal-stdio__*`; the two commands /zen and /zen-continue, which called a `zen` server that does not exist, are deleted.
5. Pins every command's `model:` to a current Claude ID, tier preserved (25 files at `claude-sonnet-5-6`, 1 at `claude-haiku-5-5`).
6. `src/dopemux/mcp/fleet_catalog.py`: `_CONPORT_TOOL_SNAPSHOT` becomes the 17 live SSE tool names (it held the old `conport_*` names).
7. New `tests/arch/test_claude_command_references.py` (the drift gate, 609 lines, with negative controls): checks `mcp__<server>__<tool>` and `/mcp <server> <tool>` references against the captured tool lists in mcp_tool_surfaces.json, ConPort argument keys and statuses against the server source and schema.sql, model pins, and `scripts/` paths, across all of `.claude/commands/**/*.md`.
8. `docs/02-how-to/mcp-integration-guide.md`: the drift-gate coverage paragraph is rewritten.
Known limits the implementer discloses and did not fix: `pal` vs `pal-stdio` naming is inconsistent elsewhere (pre-existing); the stdio servers (pal-stdio, gpt-researcher, MCP_DOCKER) are captured with zero tools, so their tool names cannot be verified by the gate; `update_context` merge-vs-replace semantics are UNKNOWN; `save_custom_data` replaces the whole value; `/followup` can no longer link a custom_data item; `dx/implement.md` still contains a pre-existing absolute workspace path (it appears in main already; the change reduces the count).

VALIDATION ALREADY RUN (by the team lead on the merged tree at head; you cannot re-run it)
- `pytest tests/arch tests/unit/test_mcp_fleet_catalog.py tests/unit/test_mcp_fleet_catalog_merge_safety.py tests/unit/test_mcp_fleet_catalog_profile_quarantine.py tests/unit/test_litellm_unlisted_model_fallbacks.py`: 300 passed, exit 0. flake8 (repo defaults) on the new test file: clean. `black --check` would reformat the new test file (about 32 changed lines at line length 88); black is run only by `make format`, not by CI or pre-commit, and fleet_catalog.py fails it on main too.
- Change-contract validator: PASS, max lane L2. `git diff --check` of the non-proof paths against main: PASS.
- GitHub CI at head: all checks pass or are skipped except the two that wait for this audit (independent embedded audit, PR Steward final readiness).
- NOT run: full `make test`; a live ConPort :3005 qualification of the tool calls (the tool list comes from mcp_tool_surfaces.json, captured 2026-07-16, and from the server source shown below).

WHAT TO CHECK
1. ConPort tool names and arguments: for every changed command, is every ConPort tool it names in the live SSE surface (server.py, and the 17 names in mcp_tool_surfaces.json), with required arguments present and no argument the tool would reject or silently drop? Look hardest at update_progress (`updates`), log_decision, get_progress (`status`), search_content, save_custom_data/get_custom_data and `workspace_id` usage.
2. Statuses and enumerations: do all status values in the commands match schema.sql, including the mappings in /dx:implement and /followup?
3. Writer/reader pairs: for each record a command writes (`research/last_research`, `dx_session/last_session`, caveats, mem/scratch categories), is there a reader that looks under the same category and key and reads the same fields? Does `get_custom_data` return something the commands' `record.value.<field>` reads can use (check the handler in enhanced_server.py)? Does Step 4.5 of /dx:implement keep the fields Step 2.2 wrote when `save_custom_data` replaces the value?
4. Deleted and renamed targets: anything still pointing at the deleted /zen and /zen-continue, at the removed scripts, at `sequential_thinking`/`task-master-ai`, or at `mcp__pal__*`? (The DERIVED context lists every `mcp__` token left in the commands.)
5. The drift gate (tests/arch/test_claude_command_references.py): are the regexes and checks sound (false negatives that let a real dead name through, false positives that fail valid text), are the negative controls real (would they fail if the check were removed), is the test deterministic, offline and independent of cwd and test order, and does it read the server source and schema safely? Is the allowed-model set sound?
6. fleet_catalog.py: does `_CONPORT_TOOL_SNAPSHOT` equal the 17 tools `server.py` registers with `@mcp.tool()` and the 17 in mcp_tool_surfaces.json, exactly? Does any consumer of the snapshot (find_unknown_command_tool_surfaces, tests/arch/test_mcp_fleet_catalog_contract.py) still depend on the old names?
7. Privacy and hygiene: does the diff add any absolute home path, user name, email, token or secret? Anything misleading in the documentation text (docs/02-how-to/mcp-integration-guide.md) against the code?
8. Anything else wrong, misleading or risky in the diff, including in the CONTEXT blocks where the change depends on them.

"""

parts = [
    header, FORMAT,
    "\n===== CHANGED FILES (git diff --name-status, excluding proof/**)\n", names,
    f"\n===== EXCLUDED_PROOF_PATHS ({n_excluded} paths under proof/**, not part of the subject; first 40 shown)\n",
    "\n".join(excluded.splitlines()[:40]), "\n",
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
print("FILES", len(paths), "EXCLUDED_PROOF", n_excluded)
print("INSTRUCTION_LIKE", scan["match_count"])
print("PROMPT_BYTES", len(text.encode()))
print("PROMPT_SHA256", hashlib.sha256(text.encode()).hexdigest())

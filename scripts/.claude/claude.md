# Scripts Context

> **TL;DR**: Automation scripts with clear output and error handling. Organized by purpose. Use argparse, emit progress with emojis.

**Inherits**: root `.claude/claude.md`

---

## Script Organization

```
scripts/
├── deploy/            # Stack management (deployment/, setup/, migration/ inside)
├── indexing/          # Code/doc indexing
├── monitoring/        # Health checks
├── docs_audit/        # Documentation auditing
├── audit/             # General audits
├── ci/                # CI gate scripts
├── commandcode_router/  # Builds config/commandcode catalog (hash-gated vs proof/CCAR-002)
├── governance/        # Governance validators
├── governed_execution/  # Governed-execution benchmark (benchmark.py, model-free)
├── opencode/          # OpenCode helpers
├── pal/               # PAL helpers
├── proofs/            # Proof-bundle tooling
├── dev/               # Developer utilities
├── mcp/               # MCP server scripts
├── mcp-wrappers/      # MCP wrapper scripts
├── orchestrator/      # Orchestrator scripts
├── routing/           # Routing helpers
├── runner/            # dopemux-run.sh: launcher used by the .claude/settings.json hooks and the .mcp.json bridge entries
├── skills/            # Skill-related scripts
├── sql/               # SQL utilities
├── ui/                # UI scripts
├── utilities/         # General utilities
├── webhooks/          # Webhook handlers
├── memory/            # Memory/context scripts
├── migration/         # Migration scripts
├── external-references/ # External reference tooling
├── git-hooks/         # Git hook scripts
├── gpt-researcher/    # GPT-Researcher helpers
├── legacy/            # Legacy scripts
├── legacy_tmux/       # Legacy tmux scripts
├── mobile/            # Mobile-specific scripts
└── env_outputs/       # Environment output artifacts
```

Note: `deployment/`, `testing/`, `maintenance/` do **not** exist at top level. Bring up the full stack with `dopemux mcp start-all`; `dopemux mcp doctor` only diagnoses the repo sidecars, `smoke_up.sh`'s runtime gate only gates the hardcoded conport/dopecon-bridge/task-orchestrator, and `tools/ports_health_audit.py --mode runtime` probes every registry service but only writes a report (always exits 0) — there is no single enforcing full-stack health gate (`dopemux mcp start` only starts the worktree-scoped conport/dope-memory sidecars and the host-singleton task-orchestrator on :7890, which serves one active project at a time); never raw `docker compose up`.

---

## Key Scripts

| Script | Purpose |
|--------|---------|
| `docs_validator.py` | Validate doc frontmatter |
| `docs_frontmatter_guard.py` | Fix frontmatter issues |
| `docs_normalize.py` | Normalize filenames |
| `smoke_up.sh` | Bring up smoke stack + runtime gate |
| `deploy/deployment/stack_status.sh` | Stack status |
| `sync_personas.py` | Mirror canonical `.claude/personas` → packaged `src/dopemux/personas` (`--check` is read-only) |

---

## Script Standards

### Python
```python
#!/usr/bin/env python3
import argparse, logging, sys

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)

def main():
    parser = argparse.ArgumentParser(description="...")
    args = parser.parse_args()
    
    logger.info("🚀 Starting...")
    # logic
    logger.info("✅ Complete")
    return 0

if __name__ == "__main__":
    sys.exit(main())
```

### Bash
```bash
#!/bin/bash
set -euo pipefail

log_info() { echo "[INFO] $1"; }
log_success() { echo "✅ $1"; }
log_error() { echo "❌ $1" >&2; }
```

---

## ADHD Patterns

- **Progress bars** - Show `[████████░░] 80%`
- **Clear errors** - `❌ Error: [details] 💡 Suggestion`
- **Execution summary** - `✅ 5 passed, ❌ 1 failed, ⏱️ 12s`
- **Emoji status** - 🚀 🛑 ✅ ❌ ⚠️ 📊
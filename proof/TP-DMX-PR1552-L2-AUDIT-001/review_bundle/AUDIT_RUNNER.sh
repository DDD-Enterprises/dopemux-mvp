#!/bin/bash
# Run one contained Claude Code CLI audit shard (route qualified by canaries C4 and C5).
# Usage: run_shard.sh <shard_dir> <work_root>
#   <shard_dir>/prompt.txt goes on stdin; the raw stream-json goes to <shard_dir>/raw.ndjson.
#   The child runs in <work_root>/<shard>/work, which must be empty before and is listed after.
#   Run it outside the Bash sandbox: the CLI login is in the keychain. The child has zero tools.
set -u
SHARD_DIR=$(cd "$1" && pwd) || exit 92
WORK_ROOT="$2"
SHARD=$(basename "$SHARD_DIR")
WORK="$WORK_ROOT/$SHARD/work"
mkdir -p "$WORK" || exit 93
if [ -n "$(ls -A "$WORK")" ]; then echo "work dir not empty: $WORK" >&2; exit 90; fi
for f in raw.ndjson exit_code; do
  if [ -e "$SHARD_DIR/$f" ]; then echo "refusing to overwrite $SHARD_DIR/$f" >&2; exit 94; fi
done
SETTINGS='{"disableAllHooks": true, "outputStyle": "default"}'
CMD=(claude -p --model claude-sonnet-5-5 --effort high --tools "" --strict-mcp-config --disable-slash-commands
     --settings "$SETTINGS" --no-session-persistence --permission-mode default --include-hook-events
     --output-format stream-json --verbose)
{
  printf '%q ' "${CMD[@]}"; printf '< prompt.txt\n'
  echo "cwd: $WORK"
  echo "claude: $(command -v claude) $(claude --version 2>/dev/null)"
} > "$SHARD_DIR/invocation.txt"
date -u +%Y-%m-%dT%H:%M:%SZ > "$SHARD_DIR/started_at"
cd "$WORK" || exit 91
"${CMD[@]}" < "$SHARD_DIR/prompt.txt" > "$SHARD_DIR/raw.ndjson" 2> "$SHARD_DIR/stderr.txt"
rc=$?
echo "$rc" > "$SHARD_DIR/exit_code"
date -u +%Y-%m-%dT%H:%M:%SZ > "$SHARD_DIR/finished_at"
ls -A "$WORK" > "$SHARD_DIR/workdir_after.txt"
exit "$rc"

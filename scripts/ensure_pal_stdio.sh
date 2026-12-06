#!/usr/bin/env bash
# ensure_pal_stdio.sh — make the pal-stdio MCP server usable, idempotently.
#
# Why this exists:
#   pal-stdio serves streamable HTTP on 127.0.0.1:3003/mcp. The container can
#   be "Up" yet fail every tool call if the HTTP front did not start. This
#   script probes MCP initialize over HTTP and self-heals once.
#
#   Diagnosis: claudedocs/pal-stdio-model-context-diagnosis-2026-07-16.md
#
# Behaviour (fail-closed):
#   1. ensure the container is running (docker compose up -d pal-stdio if not)
#   2. probe stdio health via an MCP `initialize` handshake
#   3. if the probe fails, restart the container once and re-probe
#      (NOTE: a restart drops in-flight HTTP MCP sessions on that container)
#   4. exit 0 only when a valid serverInfo response is observed; else exit 1
#
# Health here means "server imports + MCP registry are OK" — it is independent of
# model-provider credentials (initialize makes no provider call). A healthy probe
# with failing tool calls points at provider creds, not this server.
set -euo pipefail

CONTAINER="mcp-pal-stdio"
COMPOSE_SERVICE="pal-stdio"
PAL_PORT="${PAL_STDIO_PORT:-3003}"
PAL_URL="${PAL_STDIO_URL:-http://127.0.0.1:${PAL_PORT}/mcp}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INIT_REQ='{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"ensure_pal_stdio","version":"1"}}}'

log() { printf '%s\n' "$*" >&2; }

# Portable bounded-timeout wrapper (macOS lacks GNU timeout by default).
TIMEOUT_BIN=""
for c in timeout gtimeout; do
  if command -v "$c" >/dev/null 2>&1; then TIMEOUT_BIN="$c"; break; fi
done

is_running() {
  [ "$(docker inspect -f '{{.State.Running}}' "$CONTAINER" 2>/dev/null || echo false)" = "true" ]
}

# Returns 0 iff /mcp answers `initialize` with a serverInfo result.
# DELETE the probe session so initialize does not leak a stateful transport.
probe() {
  local out headers session
  headers="$(mktemp)"
  if [ -n "$TIMEOUT_BIN" ]; then
    out="$("$TIMEOUT_BIN" 30 curl -fsS -m 20 -D "$headers" \
      -H 'Content-Type: application/json' \
      -H 'Accept: application/json, text/event-stream' \
      -d "$INIT_REQ" "$PAL_URL" 2>/dev/null | head -c 4000 || true)"
  else
    out="$(curl -fsS -m 20 -D "$headers" \
      -H 'Content-Type: application/json' \
      -H 'Accept: application/json, text/event-stream' \
      -d "$INIT_REQ" "$PAL_URL" 2>/dev/null | head -c 4000 || true)"
  fi
  session="$(awk 'BEGIN{IGNORECASE=1} /^mcp-session-id:/{gsub(/\r/,"",$2); print $2; exit}' "$headers")"
  rm -f "$headers"
  if [ -n "${session:-}" ]; then
    curl -fsS -m 10 -X DELETE \
      -H "Mcp-Session-Id: $session" \
      -H 'Accept: application/json, text/event-stream' \
      "$PAL_URL" >/dev/null 2>&1 || true
  fi
  printf '%s' "$out" | grep -q '"serverInfo"'
}

# 0. Profile-gated `pal` does not stop an already-running mcp-pal.
if [ "$(docker inspect -f '{{.State.Running}}' mcp-pal 2>/dev/null || echo false)" = "true" ]; then
  log "⚠️  leftover mcp-pal still bound — removing so pal-stdio can use 3003"
  docker rm -f mcp-pal >/dev/null 2>&1 || true
fi

# 1. Ensure the container is running.
if ! is_running; then
  log "⚠️  $CONTAINER is not running — starting via docker compose"
  ( cd "$REPO_ROOT" && docker compose up -d "$COMPOSE_SERVICE" >/dev/null )
  sleep 2
fi

# 2. Probe HTTP health.
if probe; then
  log "✅ $CONTAINER healthy (MCP initialize OK)"
  exit 0
fi

# 3. Self-heal: restart once, then re-probe.
log "❌ $CONTAINER is up but the HTTP probe failed — restarting once"
docker restart "$CONTAINER" >/dev/null 2>&1 || {
  log "🚨 docker restart $CONTAINER failed"
  exit 1
}
sleep 2
if probe; then
  log "✅ $CONTAINER healthy after restart"
  exit 0
fi

# 4. Fail closed.
log "🚨 $CONTAINER still unhealthy after restart — needs manual investigation"
log "   see: claudedocs/pal-stdio-model-context-diagnosis-2026-07-16.md"
exit 1

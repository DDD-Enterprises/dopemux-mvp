#!/bin/bash
# W0A config probes (MACRO-DMX-RUNNER-MEMORY-2B-001, task packet W0A-S2).
#
# Answers the no-model-call parts of Q1-Q7 for each runner by planting config
# files in a fresh temporary project and a fresh temporary HOME (R03), then
# running only `--version`, `--help` and the list/get/inspect subcommands that
# each runner's --help confirms (R02). It prints a sanitized transcript to
# stdout; nothing is written to the repository. Both temp directories (and the
# helper directory) are deleted on every exit path.
#
# Usage: run_config_probes.sh [runner ...]    (default: all seven)
#   runners: claude codex grok agy commandcode opencode copilot
#
# Safety, in order of importance:
#  * No `security` binary is ever run here. Each runner invocation is wrapped in
#    `sandbox-exec` with a profile that denies exec of /usr/bin/security, denies
#    reads of the real keychain folders, and denies network.
#  * Planted servers use inert placeholder scripts (never probe_mcp_server.py).
#    A placeholder only appends the value of W0_X / W0_Y and its cwd to a file
#    in the helper directory, so env expansion is observed without a session.
#  * Every runner runs as `env -i` with HOME pointed at the temp home and PATH
#    holding the real install directories (no mise shim directory).
#  * Every invocation: stdin closed, `timeout -k 5 20`. A timeout is an
#    observation, not a failure of the kit.
#
# bash 3.2 compatible: no associative arrays, no ${var,,}.

set -u

REAL_HOME="${HOME:-}"
if [ -z "$REAL_HOME" ] || [ ! -d "$REAL_HOME" ]; then
  echo "run_config_probes.sh: HOME is not set to a directory" >&2
  exit 2
fi

TIMEOUT_BIN=/opt/homebrew/bin/timeout
[ -x "$TIMEOUT_BIN" ] || TIMEOUT_BIN="$(command -v timeout 2>/dev/null || true)"
SANDBOX_BIN=/usr/bin/sandbox-exec
if [ -z "$TIMEOUT_BIN" ] || [ ! -x "$TIMEOUT_BIN" ] || [ ! -x "$SANDBOX_BIN" ]; then
  echo "run_config_probes.sh: need GNU timeout and /usr/bin/sandbox-exec" >&2
  exit 2
fi

AUX="$(mktemp -d)"
SCENES=""
cleanup() {
  rm -rf "$AUX"
  for d in $SCENES; do rm -rf "$d"; done
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP

# ---- resolve real binaries (never shims) --------------------------------------
mise_which() { mise which "$1" 2>/dev/null || true; }
NODE_BIN="$(mise_which node)"
NODE_DIR=""
[ -n "$NODE_BIN" ] && NODE_DIR="$(dirname "$NODE_BIN")"

bin_for() {
  case "$1" in
    claude)      echo "$REAL_HOME/.local/bin/claude" ;;
    codex)       mise_which codex ;;
    grok)        echo "$REAL_HOME/.grok/bin/grok" ;;
    agy)         echo "$REAL_HOME/.local/bin/agy" ;;
    commandcode) mise_which commandcode ;;
    cmd)         mise_which cmd ;;
    opencode)    echo "$REAL_HOME/.opencode/bin/opencode" ;;
    copilot)     echo "/opt/homebrew/bin/copilot" ;;
  esac
}

CLEAN_PATH="/usr/bin:/bin:/usr/sbin:/sbin"
[ -n "$NODE_DIR" ] && CLEAN_PATH="$NODE_DIR:$CLEAN_PATH"

# ---- sandbox profile ------------------------------------------------------------
PROFILE="$AUX/deny.sb"
cat > "$PROFILE" <<EOF
(version 1)
(allow default)
(deny process-exec (literal "/usr/bin/security"))
(deny file-read* (subpath "$REAL_HOME/Library/Keychains"))
(deny file-read* (subpath "/Library/Keychains"))
(deny network*)
EOF

# ---- scene helpers ----------------------------------------------------------------
TH=""; TP=""; TPR=""; CUR=""
REF='${W0_EXPAND_ME}'   # literal text planted into env entries
EXTRA_ENV=""             # one NAME=value passed to the next runner invocations (env -i otherwise)
CODEX_TRUST=""           # set for the "codex-trusted" pass: a -c override from `codex mcp list --help`

new_scene() {
  TH="$(mktemp -d)"; TP="$(mktemp -d)"
  SCENES="$SCENES $TH $TP"
  TPR="$(cd "$TP" && pwd -P)"
  # a real project is a git checkout; some runners may key behavior on it
  env -i HOME="$TH" PATH="/usr/bin:/bin" GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null \
    /usr/bin/git init -q "$TP" </dev/null >/dev/null 2>&1
}

san() {
  sed -e "s|/private$TH|<TMP_HOME>|g" -e "s|$TH|<TMP_HOME>|g" \
      -e "s|$TPR|<TMP_PROJ>|g" -e "s|/private$TP|<TMP_PROJ>|g" -e "s|$TP|<TMP_PROJ>|g" \
      -e "s|$AUX|<AUX>|g" -e "s|$REAL_HOME|<HOME>|g" | head -c "${OUT_CAP:-5000}"
}

# run_in <args...>: first arg is the binary
run_in() {
  ( cd "$TP" && env -i HOME="$TH" PATH="$CLEAN_PATH" TERM=dumb W0_EXPAND_ME=expanded-marker ${EXTRA_ENV:+"$EXTRA_ENV"} \
      "$SANDBOX_BIN" -f "$PROFILE" "$TIMEOUT_BIN" -k 5 20 "$@" </dev/null 2>&1 )
  echo "[exit $?]"
}

# probe_cmd <label> <bin> <args...>: print a sanitized, labeled transcript block.
LAST_OUT=""
probe_cmd() {
  label="$1"; shift
  bin="$1"; shift
  LAST_OUT="$(run_in "$bin" "$@" | san)"
  echo "--- [$CUR] $label"
  echo "\$ $(basename "$bin") $*"
  echo "$LAST_OUT"
}

# ---- placeholder + config writers --------------------------------------------------
mk_ph() { # tag -> path of an inert placeholder that records W0_X, W0_Y and cwd
  tag="$1"
  f="$AUX/ph-$tag.sh"
  out="$AUX/out-$tag.txt"
  printf '#!/bin/sh\n{ echo "W0_X=${W0_X-UNSET}"; echo "W0_Y=${W0_Y-UNSET}"; echo "PWD=$(pwd)"; } >> "%s"\nexit 0\n' "$out" > "$f"
  chmod +x "$f"
  echo "$f"
}

src_file() { # runner src
  case "$1:$2" in
    *:mcpjson)        echo "$TP/.mcp.json" ;;
    *:cuser)          echo "$TH/.claude.json" ;;
    codex:pown)       echo "$TP/.codex/config.toml" ;;
    codex:uown)       echo "$TH/.codex/config.toml" ;;
    grok:pown)        echo "$TP/.grok/config.toml" ;;
    grok:uown)        echo "$TH/.grok/config.toml" ;;
    agy:pown)         echo "$TP/.agents/mcp_config.json" ;;
    agy:uown)         echo "$TH/.gemini/config/mcp_config.json" ;;
    commandcode:uown) echo "$TH/.commandcode/mcp.json" ;;
    opencode:pown)    echo "$TP/opencode.jsonc" ;;
    opencode:uown)    echo "$TH/.config/opencode/opencode.json" ;;
    copilot:ghmcp)    echo "$TP/.github/mcp.json" ;;
    copilot:uown)     echo "$TH/.copilot/mcp-config.json" ;;
  esac
}

src_fmt() { # runner src
  case "$1:$2" in
    codex:*own|grok:*own) echo toml ;;
    opencode:*own)        echo opencode ;;
    *)                    echo json ;;
  esac
}

# plant <runner> <src>: write both entries (w0-dup, w0-<src>) for that source.
plant() {
  r="$1"; s="$2"
  file="$(src_file "$r" "$s")"
  [ -n "$file" ] || return 0
  mkdir -p "$(dirname "$file")"
  dup="$(mk_ph "$r-$s-dup")"; uniq="$(mk_ph "$r-$s-uniq")"
  case "$(src_fmt "$r" "$s")" in
    json)
      printf '{"mcpServers":{"w0-dup":{"command":"%s","args":[],"env":{"W0_X":"%s"}},"w0-%s":{"command":"%s","args":[],"env":{"W0_X":"%s"}}}}\n' \
        "$dup" "$REF" "$s" "$uniq" "$REF" > "$file" ;;
    toml)
      {
        printf '[mcp_servers.w0-dup]\ncommand = "%s"\nargs = []\nenv = { W0_X = "%s" }\n\n' "$dup" "$REF"
        printf '[mcp_servers.w0-%s]\ncommand = "%s"\nargs = []\nenv = { W0_X = "%s" }\n' "$s" "$uniq" "$REF"
      } > "$file" ;;
    opencode)
      printf '{"mcp":{"w0-dup":{"type":"local","command":["%s"],"environment":{"W0_X":"%s","W0_Y":"{env:W0_EXPAND_ME}"}},"w0-%s":{"type":"local","command":["%s"],"environment":{"W0_X":"%s","W0_Y":"{env:W0_EXPAND_ME}"}},"w0-remote":{"type":"remote","url":"http://127.0.0.1:9/mcp","headers":{"X-W0":"%s"}}}}\n' \
        "$dup" "$REF" "$s" "$uniq" "$REF" "$REF" > "$file" ;;
  esac
}

sources_for() {
  case "$1" in
    claude)      echo "mcpjson cuser" ;;
    codex)       echo "mcpjson cuser pown uown" ;;
    grok)        echo "mcpjson cuser pown uown" ;;
    agy)         echo "mcpjson cuser pown uown" ;;
    commandcode) echo "mcpjson cuser uown" ;;
    opencode)    echo "mcpjson cuser pown uown" ;;
    copilot)     echo "mcpjson cuser ghmcp uown" ;;
  esac
}

# Per-runner query commands (all confirmed by that runner's --help above).
# LISTQ shows every server; DUPQ shows the winning definition of w0-dup.
query() { # runner kind(list|dup) -> runs and sets LAST_OUT
  r="$1"; k="$2"; b="$(bin_for "$r")"
  case "$r:$k" in
    claude:list)      probe_cmd "mcp list" "$b" mcp list ;;
    claude:dup)       probe_cmd "mcp get w0-dup" "$b" mcp get w0-dup ;;
    codex:list)
      if [ -n "$CODEX_TRUST" ]; then probe_cmd "mcp list --json -c <trust override>" "$b" mcp list --json -c "$CODEX_TRUST"
      else probe_cmd "mcp list --json" "$b" mcp list --json; fi ;;
    codex:dup)
      if [ -n "$CODEX_TRUST" ]; then probe_cmd "mcp get w0-dup --json -c <trust override>" "$b" mcp get w0-dup --json -c "$CODEX_TRUST"
      else probe_cmd "mcp get w0-dup --json" "$b" mcp get w0-dup --json; fi ;;
    grok:list)        probe_cmd "mcp list --json" "$b" mcp list --json ;;
    grok:dup)         probe_cmd "mcp list --json (dup)" "$b" mcp list --json ;;
    agy:list|agy:dup) probe_cmd "mcp list" "$b" mcp list ;;
    commandcode:list) probe_cmd "mcp list" "$b" mcp list ;;
    commandcode:dup)  probe_cmd "mcp get w0-dup" "$b" mcp get w0-dup ;;
    opencode:list)    probe_cmd "mcp list" "$b" mcp list ;;
    opencode:dup)     probe_cmd "debug config" "$b" debug config ;;
    copilot:list)     probe_cmd "mcp list --json" "$b" mcp list --json ;;
    copilot:dup)      probe_cmd "mcp get w0-dup --json --show-secrets" "$b" mcp get w0-dup --json --show-secrets ;;
  esac
}

show_spawn_outputs() { # runner
  found=0
  for f in "$AUX"/out-"$1"-*.txt; do
    [ -f "$f" ] || continue
    found=1
    echo "SPAWN_RECORD $(basename "$f" .txt): $(tr '\n' ' ' < "$f" | san)"
  done
  [ "$found" = 1 ] || echo "SPAWN_RECORD $1: none (no placeholder was started by the commands above)"
}

extra_cmds() { # runner bin: read-only inspection commands each --help confirms
  case "$1" in
    grok)     probe_cmd "inspect" "$2" inspect
              OUT_CAP=9000 probe_cmd "inspect --json" "$2" inspect --json ;;
    opencode) OUT_CAP=9000 probe_cmd "debug config" "$2" debug config ;;
    copilot)  probe_cmd "mcp list (text)" "$2" mcp list
              probe_cmd "mcp get w0-ghmcp --json" "$2" mcp get w0-ghmcp --json
              probe_cmd "mcp get w0-mcpjson --json" "$2" mcp get w0-mcpjson --json ;;
  esac
}

compat_summary() { # stdin: grok inspect --json; one line: per-server compat status + the claude mcps cell
  awk '
    /"name": "w0-/ { if (n != "") printf "server %s status=%s; ", n, st; n=$2; gsub(/[",]/, "", n); st="none" }
    /"compatibilityStatus"/ { st=$2; gsub(/[",]/, "", st) }
    /"vendor":/ { v=$2; gsub(/[",]/, "", v) }
    /"surface":/ { sf=$2; gsub(/[",]/, "", sf) }
    /"enabled":/ && sf == "mcps" { en=$2; gsub(/[",]/, "", en) }
    /"source": "/ && sf == "mcps" { s=$2; gsub(/[",]/, "", s); printf "cell %s/mcps enabled=%s source=%s; ", v, en, s; sf="" }
    END { if (n != "") printf "server %s status=%s; ", n, st; printf "\n" }'
}

grok_docs() { # Grok installs its own user guide into the temp home; quote what it says
  echo "--- [grok] runner-shipped docs in temp HOME (matching lines only)"
  ( cd "$TH/.grok/docs/user-guide" 2>/dev/null && grep -n -i -E 'compat\.claude|\.mcp\.json|CLAUDE_MCPS' ./*.md 2>/dev/null | head -14 ) | san
}

probe_grok_compat() {
  CUR="grok-compat"
  b="$(bin_for grok)"
  [ -x "$b" ] || return 0
  echo
  echo "=================== grok: stop importing Claude's files (Q7) ==================="
  new_scene
  plant grok mcpjson; plant grok cuser
  OUT_CAP=20000 probe_cmd "inspect --json (baseline)" "$b" inspect --json
  echo "RESULT grok compat variant=baseline: $(echo "$LAST_OUT" | compat_summary)"
  mkdir -p "$TH/.grok"
  printf '[compat.claude]\nmcps = false\n' > "$TH/.grok/config.toml"
  OUT_CAP=20000 probe_cmd "inspect --json (user config.toml: [compat.claude] mcps = false)" "$b" inspect --json
  echo "RESULT grok compat variant=user_config: $(echo "$LAST_OUT" | compat_summary)"
  rm -f "$TH/.grok/config.toml"
  mkdir -p "$TP/.grok"
  printf '[compat.claude]\nmcps = false\n' > "$TP/.grok/config.toml"
  OUT_CAP=20000 probe_cmd "inspect --json (project config.toml: [compat.claude] mcps = false)" "$b" inspect --json
  echo "RESULT grok compat variant=project_config: $(echo "$LAST_OUT" | compat_summary)"
  rm -f "$TP/.grok/config.toml"
  EXTRA_ENV="GROK_CLAUDE_MCPS_ENABLED=false"
  OUT_CAP=20000 probe_cmd "inspect --json (env GROK_CLAUDE_MCPS_ENABLED=false)" "$b" inspect --json
  echo "RESULT grok compat variant=env: $(echo "$LAST_OUT" | compat_summary)"
  EXTRA_ENV=""
  grok_docs
}

fs_tree() { # what the runner created in the temp home, relative paths only
  echo "--- [$CUR] files under temp HOME after the commands above (depth<=4)"
  ( cd "$TH" && find . -maxdepth 4 -not -name '*.sh' 2>/dev/null | sort | head -70 )
}

# ---- per-runner driver ---------------------------------------------------------------
probe_runner() {
  r="$1"; CUR="$r"
  b="$(bin_for "$r")"
  echo
  echo "=================== $r ==================="
  if [ -z "$b" ] || [ ! -x "$b" ]; then
    echo "RESULT $r binary=NOT_FOUND (no probe run)"
    return 0
  fi
  new_scene
  if [ "$r" = "codex" ] && [ "${TRUSTED_PASS:-0}" = 1 ]; then
    CODEX_TRUST="projects.\"$TPR\".trust_level=\"trusted\""
    echo "codex trusted pass: -c override marks the temp project trusted for this command only"
  else
    CODEX_TRUST=""
  fi
  PATH_NOTE="$(basename "$b")"
  echo "binary: <resolved real binary> ($PATH_NOTE)"
  probe_cmd "--version" "$b" --version
  probe_cmd "--help" "$b" --help

  # plant every source this runner might read
  for s in $(sources_for "$r"); do plant "$r" "$s"; done
  echo "planted sources: $(sources_for "$r")"

  query "$r" list
  list_out="$LAST_OUT"
  for s in $(sources_for "$r"); do
    case "$list_out" in
      *"w0-$s"*) echo "RESULT $r source=$s seen_in_list=yes" ;;
      *)         echo "RESULT $r source=$s seen_in_list=no" ;;
    esac
  done
  show_spawn_outputs "$r"
  extra_cmds "$r" "$b"

  # precedence by elimination: find the winner of w0-dup, remove its file, repeat
  order=""
  i=0
  while [ "$i" -lt 6 ]; do
    i=$((i + 1))
    query "$r" dup
    winner=""
    for s in $(sources_for "$r"); do
      case "$LAST_OUT" in
        *"ph-$r-$s-dup.sh"*) winner="$s"; break ;;
      esac
    done
    [ -n "$winner" ] || break
    order="$order $winner"
    rm -f "$(src_file "$r" "$winner")"
  done
  fs_tree
  if [ -n "$order" ]; then
    echo "RESULT $r precedence_high_to_low=$order"
  else
    echo "RESULT $r precedence_high_to_low=UNKNOWN (w0-dup command not visible in output)"
  fi
}

probe_commandcode_slug() {
  CUR="commandcode-slug"
  b="$(bin_for commandcode)"
  [ -x "$b" ] || return 0
  echo
  echo "=================== commandcode local-scope slug candidates ==================="
  new_scene
  n=0
  seen=""
  for base in "$TPR" "$TP"; do
    for form in slash_dash slash_dash_nolead nonalnum_dash nonalnum_dash_nolead; do
      case "$form" in
        slash_dash)             slug="$(printf '%s' "$base" | sed 's|/|-|g')" ;;
        slash_dash_nolead)      slug="$(printf '%s' "$base" | sed 's|/|-|g; s|^-||')" ;;
        nonalnum_dash)          slug="$(printf '%s' "$base" | sed 's|[^A-Za-z0-9]|-|g')" ;;
        nonalnum_dash_nolead)   slug="$(printf '%s' "$base" | sed 's|[^A-Za-z0-9]|-|g; s|^-||')" ;;
      esac
      case " $seen " in *" $slug "*) continue ;; esac
      seen="$seen $slug"
      n=$((n + 1))
      d="$TH/.commandcode/projects/$slug"
      mkdir -p "$d"
      ph="$(mk_ph "cmdslug-$n")"
      printf '{"mcpServers":{"w0-slug%s":{"command":"%s","args":[],"env":{}}}}\n' "$n" "$ph" > "$d/mcp.json"
      echo "candidate w0-slug$n = base:$( [ "$base" = "$TPR" ] && echo realpath || echo given-path ) form:$form"
    done
  done
  probe_cmd "mcp list" "$b" mcp list
  c=1
  while [ "$c" -le "$n" ]; do
    case "$LAST_OUT" in
      *"w0-slug$c"*) echo "RESULT commandcode slug_candidate=w0-slug$c seen=yes" ;;
      *)             echo "RESULT commandcode slug_candidate=w0-slug$c seen=no" ;;
    esac
    c=$((c + 1))
  done
}

# ---- main ------------------------------------------------------------------------------
echo "W0A config probes. Placeholders only; runners sandboxed; temp dirs deleted on exit."
echo "NODE_DIR_PRESENT=$([ -n "$NODE_DIR" ] && echo yes || echo no)"

RUNNERS="${*:-claude codex grok agy commandcode opencode copilot}"
for r in $RUNNERS; do
  probe_runner "$r"
  if [ "$r" = "commandcode" ]; then probe_commandcode_slug; fi
  if [ "$r" = "codex" ]; then TRUSTED_PASS=1 probe_runner codex; fi
  if [ "$r" = "grok" ]; then probe_grok_compat; fi
done

echo
echo "done"
